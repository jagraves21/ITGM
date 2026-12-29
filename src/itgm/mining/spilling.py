"""Searching one pattern at a time with a results folder.

A search that extends one pattern at a time can need any instance list next, but most of
the time it needs one that it found a short time ago, and most lists are never needed
again. So :class:`SpillingStore` keeps new lists in memory. When they take up more than
:data:`MEMORY` numbers, it writes the oldest to a file of their own, ``lists-0001`` and
so on, until half of that is left. ``docs/theory/mining.md`` compares other orders.

Every few minutes, and when the search ends, :meth:`SpillingStore.save_state` brings the
folder up to date. The folder then looks as if the search had just been stopped and its
result saved, plus two files that say how to go on (see :mod:`~itgm.mining.state`) and
the instances of all patterns that are still needed. The new files are written beside
the old ones, under names ending in ``.final``, and replace them all at once, as at the
end of any other search (see :mod:`~itgm.mining.disk`). So after a crash at any moment,
the folder holds the search as it was the last time.

Files with lists that nothing needs any more are removed then too, but not before,
because the folder may still need them. If more than half of what the files hold is not
needed, or if there are many files, the rest is copied to a new one first.
"""

from __future__ import annotations

import os
import time
import zlib
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import NamedTuple

from itgm.errors import DiskError, FormatError, MiningError
from itgm.graphs import Dataset, Graph
from itgm.io import read_dataset
from itgm.io.native import graph_lines
from itgm.mining.binary import InstanceFile, ListRecord, sync
from itgm.mining.disk import FolderStore, _failures, is_settling, settle
from itgm.mining.joined import Joined
from itgm.mining.result import MinedPattern, Progress
from itgm.mining.saved import (
	FINAL,
	FINISHED,
	LISTS,
	PART,
	RUNNING,
	STOPPED,
	ResultWriter,
	Run,
	format_text,
	graphs_head,
	read_text,
	size_file,
	size_files,
	write_text,
)
from itgm.mining.settings import Settings
from itgm.mining.state import (
	SEARCH,
	SEARCH_GRAPHS,
	SearchState,
	parse_state,
	state_lines,
	with_first_scores,
)
from itgm.mining.store import InstanceList

MEMORY = 50_000_000
"""How many instance numbers to keep in memory. Each takes 4 bytes."""

INTERVAL, SHARE = 300, 20
"""The folder is brought up to date after ``INTERVAL`` seconds, or if that takes long,
after ``SHARE`` times as long as it took the last time."""

OVERHEAD, PER_PATTERN = 2000, 300
"""About how many bytes the files other than those with lists take, and how many more
for each pattern at least."""

MOST_FILES = 50
"""How many files with lists there may be before they are joined."""


class _Place(NamedTuple):
	"""Where a list is on the disk."""

	file: InstanceFile
	record: ListRecord

	@property
	def bytes(self) -> int:
		return self.record.count * self.record.per_instance * self.file.width


class SpillingStore(FolderStore):
	"""See :mod:`~itgm.mining.spilling`."""

	saves_state = True

	def _begin(self) -> None:
		self._memory: dict[int, tuple[Graph, InstanceList]] = {}
		"""The lists in memory, oldest first."""
		self._held = 0
		"""How many numbers they have."""
		self._unsaved = 0
		"""How many of those are not on the disk."""
		self._places: dict[int, _Place] = {}
		"""The lists on the disk that are still needed. A list can be in both."""
		self._files: list[InstanceFile] = []
		self._next_file = 1
		self._results = 0
		"""How many bytes the folder's other files have."""
		self._num_saved = 0
		"""How many patterns those have."""
		self._stuck = 0
		"""How many bytes were not needed when it was last brought up to date, but are
		in files with others that were."""
		self._saved, self._took = time.monotonic(), 0.0

	def _create_first(self) -> None:
		self._describe(RUNNING)
		links = () if self.settings.extension_graph else None
		self._save_files(SearchState(), Progress(0, (), ()), (), links, RUNNING, "")

	# -- the instances ------------------------------------------------------------

	def start(self, size: int) -> None:
		pass

	def save(self, number: int, pattern: Graph, instances: InstanceList) -> None:
		self._memory[number] = pattern, instances
		self._held += len(instances.numbers)
		self._unsaved += len(instances.numbers)
		if self._held > MEMORY:
			self._spill(MEMORY // 2)

	def load(self, number: int, pattern: Graph) -> InstanceList:
		if number in self._memory:
			return self._memory[number][1]
		file, record = self._places[number]
		numbers = file.numbers(record)
		return self._packer.unpack(pattern, record.per_instance, numbers)

	def discard(self, number: int) -> None:
		self._forget(number)
		self._places.pop(number, None)

	def _forget(self, number: int) -> None:
		if number in self._memory:
			_, instances = self._memory.pop(number)
			self._held -= len(instances.numbers)
			if number not in self._places:
				self._unsaved -= len(instances.numbers)

	def _spill(self, most: int) -> None:
		"""Remove the oldest lists from memory until it has at most this many numbers.
		Those that are not on the disk yet are written there."""
		out, left = [], self._held
		for number, (_, instances) in self._memory.items():
			if left <= most:
				break
			out.append(number)
			left -= len(instances.numbers)
		self._write_lists(x for x in out if x not in self._places)
		for number in out:
			self._forget(number)

	def _write_lists(self, numbers: Iterable[int]) -> None:
		"""Write these lists, which are in memory or on the disk, to a new file."""
		numbers = sorted(numbers)
		if not numbers:
			return
		name = size_file(self._next_file, LISTS)
		path = self.folder / name
		with _failures():
			self._settle_again()
			dest = self._result.instance_file(name + PART)
			try:
				for number in numbers:
					if number in self._memory:
						pattern, instances = self._memory[number]
						dest.add(number, *self._packer.pack(pattern, instances))
					else:
						file, record = self._places[number]
						dest.add(number, record.per_instance, file.numbers(record))
				dest.close()
				os.replace(dest.path, path)
			except BaseException:
				dest.abandon()
				with suppress(OSError):
					self._remove(PART)
					self._disk.measure()
				raise
			self._next_file += 1
			self._open(path, set(numbers))

	def _open(self, path: Path, wanted: set[int]) -> None:
		file = InstanceFile(path, self.run)
		self._files.append(file)
		for record in file:
			if record.id in wanted:
				if record.id in self._memory and record.id not in self._places:
					self._unsaved -= len(self._memory[record.id][1].numbers)
				self._places[record.id] = _Place(file, record)

	def _tidy(self) -> None:
		"""Copy the lists that are needed to one file if the files hold many others, or
		if there are many files. Without room for that, they stay as they are."""
		if 2 * self._needed < self._bytes or len(self._used) > MOST_FILES:
			with suppress(DiskError):
				self._write_lists(self._places)

	@property
	def _used(self) -> list[InstanceFile]:
		"""The files that have a list that is still needed."""
		used = {id(place.file) for place in self._places.values()}
		return [file for file in self._files if id(file) in used]

	@property
	def _needed(self) -> int:
		"""How many bytes the lists take up that are still needed."""
		return sum(place.bytes for place in self._places.values())

	@property
	def _bytes(self) -> int:
		"""How many bytes all lists in the files take up."""
		return sum(file.first for file in self._files)

	@property
	def garbage(self) -> bool:
		"""Whether bringing the folder up to date makes much room."""
		return self._bytes - self._needed > self._stuck + self._disk.limit // 20

	# -- the folder ---------------------------------------------------------------

	@property
	def due(self) -> bool:
		"""Whether it is time to bring the folder up to date, or worth it because the
		room is getting less."""
		if self._disk.used > self._disk.limit // 2 and self.garbage:
			return True
		return time.monotonic() - self._saved >= max(INTERVAL, SHARE * self._took)

	def fits(self, numbers: int, found: int = 0) -> bool:
		"""Whether there is room for this many more instance numbers, and to bring the
		folder up to date with ``found`` patterns."""
		each = max(PER_PATTERN, self._results // max(self._num_saved, 10))
		results = OVERHEAD + each * found * 3 // 2  # with room for some more
		return self._room((numbers + self._unsaved) * self._width + results)

	def save_state(
		self,
		began: float,
		state: SearchState,
		progress: Progress,
		patterns: Sequence[MinedPattern],
		links: Sequence[tuple[int, int]] | None,
		reason: str | None = None,
	) -> None:
		"""Bring the folder up to date. ``patterns`` are those of the result, by ID, and
		``links`` the steps between them if the extension graph is wanted. With a
		``reason``, the search ends here for now. ``began`` is when the work for this
		began, by ``time.monotonic``."""
		self._write_lists(x for x in self._memory if x not in self._places)
		self._tidy()
		told = RUNNING if reason is None else STOPPED
		self._save_files(state, progress, patterns, links, told, reason or "")
		self._stuck = self._bytes - self._needed
		self._saved = time.monotonic()
		self._took = self._saved - began

	def _save_files(
		self,
		state: SearchState,
		progress: Progress,
		patterns: Sequence[MinedPattern],
		links: Sequence[tuple[int, int]] | None,
		told: str,
		reason: str,
	) -> None:
		used = self._used
		lists = [file.path.name for file in used]
		with self._final_files() as out:
			before = self._disk.used
			self._write_result(out, patterns, links)
			out.chosen(patterns)
			checksum = 0
			with open(out.path(SEARCH_GRAPHS), "wb") as f:
				for text in self._graphs(state):
					self._disk.write(f, text)
					checksum = zlib.crc32(text, checksum)
				sync(f)
			lines = [
				("number", f"{self.run:016x}"),
				*state_lines(state, lists, len(self._joined) > 1),
			]
			text = format_text("search", lines)
			checksum = zlib.crc32(text.encode(), checksum)
			text += f"checksum {checksum:08x}\n"
			write_text(out.path(SEARCH), text, self._disk.write)
			self._replace_files(out, told, reason, progress, lists)
			self._results = self._disk.used - before
			self._num_saved = len(state.found)
		for file in self._files:
			if file not in used:
				file.close()
		self._files = used
		with _failures():
			settle(self.folder)
			self._disk.measure()

	def _graphs(self, state: SearchState) -> Iterator[bytes]:
		"""The parts of ``search.itgm``."""
		yield graphs_head(self._data).encode()
		for number, graph in state.graphs.items():
			yield "\n".join([f"# pattern {number}", *graph_lines(graph), ""]).encode()

	def finish(
		self,
		reason: str,
		progress: Progress,
		patterns: Sequence[MinedPattern],
		links: Sequence[tuple[int, int]] | None,
	) -> None:
		"""Turn the folder into that of a finished run, which keeps ``patterns``, sorted
		by ID."""
		save = self.settings.save_instances
		with self._final_files() as out:
			self._write_result(out, patterns, links)
			if save != "none":
				out.chosen(patterns)
			if save == "all":
				out.instances(
					patterns,
					lambda p: self.load(p.id, p.graph),
					self.settings.combine,
				)
			self._replace_files(out, FINISHED, reason, progress)
		self.close()
		with _failures():
			settle(self.folder)

	@contextmanager
	def _final_files(self) -> Iterator[ResultWriter]:
		"""Write new files beside the others, or nothing if that fails."""
		try:
			with _failures():
				self._settle_again()
				self._disk.measure()
				yield ResultWriter(
					self.folder,
					self._joined,
					self.run,
					self._order,
					self._disk.write,
					FINAL,
				)
		except BaseException:
			with suppress(OSError):
				if not is_settling(self.folder):
					self._remove(PART, FINAL)
					self._disk.measure()
			raise

	def _settle_again(self) -> None:
		"""Put new files in place if that failed before. It must come before writing
		others, because it removes files that the new ones do not name."""
		if is_settling(self.folder):
			settle(self.folder)

	def _write_result(
		self,
		out: ResultWriter,
		patterns: Sequence[MinedPattern],
		links: Sequence[tuple[int, int]] | None,
	) -> None:
		out.patterns(patterns, self.settings.importance)
		if links is not None:
			out.links(links)

	def stop(self, reason: str) -> None:
		"""Leave a run that can be resumed from the last time the folder was brought
		up to date."""
		# It can be resumed without knowing why it stopped.
		with suppress(OSError, MiningError):
			with Run(self.folder) as run:
				progress = run.progress
			self._describe(STOPPED, reason, progress)
		self.close()

	def close(self) -> None:
		for file in self._files:
			file.close()
		self._files, self._places = [], {}

	@classmethod
	def resume(
		cls, folder: Path, data: Joined | Dataset, settings: Settings, run: Run
	) -> tuple[SpillingStore, SearchState]:
		"""Go on with a stopped ``run`` in its folder. ``settings`` are its settings,
		with the limits to use from now on."""
		state, names = read_state(run)
		self = cls._again(folder, data, settings, run)
		there = size_files(folder, LISTS)
		self._next_file = max(there, default=0) + 1
		needed = {x.number for x in state.waiting}
		if settings.save_instances == "all":
			needed.update(p.id for p in state.patterns)
			needed.update(p.id for shortlist in state.best for p, _ in shortlist)
		with _failures():
			self._remove(PART, FINAL)
			for path in there.values():
				if path.name not in names:
					path.unlink()
			for name in names:
				if (folder / name).is_file():
					self._open(folder / name, needed)
			self._disk.measure()
			self._results = self._disk.used - self._bytes
			self._num_saved = len(state.found)
			self._describe(RUNNING, progress=run.progress)
		missing = needed - self._places.keys()
		if missing:
			self.close()
			raise FormatError(
				f"{folder / SEARCH} is damaged: no file has the instances of pattern "
				f"{min(missing)}"
			)
		return self, state


def read_state(run: Run) -> tuple[SearchState, list[str]]:
	"""How to go on with a stopped run, and the names of the files with instances."""
	path = run.folder / SEARCH
	lines = read_text(path, "search")
	text, mark, checksum = path.read_bytes().rpartition(b"checksum ")
	found = zlib.crc32(text, zlib.crc32((run.folder / SEARCH_GRAPHS).read_bytes()))
	if not mark or checksum.strip() != b"%08x" % found:
		raise FormatError(f"{path} or {SEARCH_GRAPHS} is damaged: the checksum differs")
	try:
		if int(dict(lines)["number"], 16) != run.number:
			raise FormatError(f"{path} belongs to another run")
		state, names = parse_state(
			lines,
			lambda: read_dataset(run.folder / SEARCH_GRAPHS),
			run.uncompressed,
			run.sizes,
			run.settings.theoretical,
			run.joined,
		)
		if run.settings.extension_graph:
			patterns = [run.with_instances(p) for p in run.patterns()]
			state.patterns = with_first_scores(patterns, state)
			state.links = run.links()
	except FormatError:
		raise
	except (KeyError, ValueError, IndexError) as exc:
		raise FormatError(f"{path} is damaged: {exc!r}") from None
	return state, names

"""Searching with a results folder: the store, its checkpoints and the disk limit.

:class:`DiskStore` keeps each size's instances in a file of its own, under a name ending
in ``.part`` until it is complete. When a size is finished, it saves in this order:

1. It renames the instance file, and writes the chosen instances of the best patterns
   of that size to another one. It adds the patterns, scores and links to the end of
   their files, and waits until the disk has everything.
2. It replaces ``checkpoint.txt`` in one step. The checkpoint says which sizes are
   finished, which patterns are the best, and how long each of the growing files is.
3. It deletes the instance file of the size before, unless its instances are wanted.

So after a crash at any moment, the last checkpoint describes a finished size, and
:meth:`DiskStore.resume` removes whatever came after it. The header of a file that still
grows says that it has 0 records; until the run is finished, the checkpoint knows
better.

At the end, :meth:`DiskStore.finish` writes the final files beside the others, under
names ending in ``.final``. A last checkpoint lists them, and only then do they replace
the files of the search. If that is interrupted, resuming completes it.
"""

from __future__ import annotations

import os
import shutil
import warnings
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import IO, Self

from itgm.errors import DiskError, MiningError
from itgm.graphs import Dataset, Graph
from itgm.mining.binary import (
	IMPORTANCES,
	PATTERNS,
	SUPPORTS,
	InstanceFile,
	InstanceWriter,
	header,
	number_width,
	pack_records,
	sync,
)
from itgm.mining.joined import Joined
from itgm.mining.result import MinedPattern, Progress
from itgm.mining.saved import (
	ALL,
	CHECKPOINT,
	CHOSEN,
	DATA,
	FINAL,
	FINISHED,
	FINISHING,
	GRAPHS,
	IMPORTANCE,
	INITIAL,
	LABELS,
	LINKS,
	LISTS,
	PART,
	RUN,
	RUNNING,
	SCORES,
	STOPPED,
	SUPPORT,
	Checkpoint,
	ResultWriter,
	Run,
	check_new,
	data_files,
	format_text,
	graphs_head,
	join,
	pattern_blocks,
	progress_lines,
	read_text,
	run_text,
	size_file,
	size_files,
	write_text,
)
from itgm.mining.settings import Settings
from itgm.mining.state import SEARCH, SEARCH_GRAPHS
from itgm.mining.store import InstanceList, Level, Store

GB = 10**9
DEFAULT_LIMIT, SPARE = 10 * GB, 5 * GB
"""Without a ``max_disk``, a run uses at most half of the free space and at most
``DEFAULT_LIMIT``, and leaves ``SPARE`` free."""

LOOK_AGAIN = 64 * 10**6
"""How many bytes to write before looking at the free space again."""


def disk_limit(folder: Path, asked: int | None, used: int = 0) -> int:
	"""How many bytes a run may use. ``used`` is what it takes up already."""
	while not folder.exists():
		folder = folder.parent
	free = shutil.disk_usage(folder).free + used
	if asked is not None:
		if asked > free:
			raise MiningError(
				f"max_disk is {asked:,} bytes, but only {free:,} are free"
			)
		return asked
	if free <= SPARE:
		raise MiningError(
			f"only {free:,} bytes are free on the disk; set max_disk to say how many "
			"the search may use"
		)
	return min(free // 2, DEFAULT_LIMIT, free - SPARE)


class Disk:
	"""Counts the bytes in a run's folder and keeps them within the limit."""

	def __init__(self, folder: Path, limit: int) -> None:
		self.folder, self.limit = folder, limit
		self.used = 0
		self._unseen = LOOK_AGAIN
		self.measure()

	def measure(self) -> None:
		if self.folder.exists():
			self.used = sum(p.stat().st_size for p in self.folder.iterdir())

	def write(self, f: IO[bytes], data: bytes) -> None:
		if self.used + len(data) > self.limit:
			raise DiskError(f"the run reached its disk limit of {self.limit:,} bytes")
		self._unseen += len(data)
		if self._unseen >= LOOK_AGAIN:
			self._unseen = 0
			if shutil.disk_usage(self.folder).free < len(data):
				raise DiskError("the disk is full")
		f.write(data)
		self.used += len(data)


@contextmanager
def _failures() -> Iterator[None]:
	"""Treat a failed write like reaching the limit."""
	try:
		yield
	except OSError as exc:
		raise DiskError(f"writing the results failed: {exc.strerror or exc}") from exc


def _sync_folder(folder: Path) -> None:
	"""Wait until the disk has the names of the files."""
	if os.name == "posix":
		fd = os.open(folder, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)


def _replace_text(path: Path, text: str) -> None:
	"""Replace a file in one step."""
	part = path.with_name(path.name + PART)
	write_text(part, text)
	os.replace(part, path)
	_sync_folder(path.parent)


class FolderStore(Store):
	"""What the stores that use a results folder share."""

	def __init__(
		self,
		folder: Path,
		data: Joined,
		settings: Settings,
		run: int,
		disk: Disk,
		order: str,
	) -> None:
		self.folder, self.settings, self.run = folder, settings, run
		self._joined, self._data = data, data.graph
		self._disk, self._order = disk, order
		self._width = number_width(self._data)
		self._result = ResultWriter(folder, data, run, order, disk.write)
		self._packer = self._result.packer
		self._begin()

	def _begin(self) -> None:
		"""Set the attributes of a store that has nothing yet."""
		raise NotImplementedError

	def _create_first(self) -> None:
		"""Write the first files after those with the data graph."""
		raise NotImplementedError

	@classmethod
	def create(
		cls,
		folder: Path,
		data: Joined | Dataset,
		settings: Settings,
		initial: Sequence[Graph] = (),
	) -> Self:
		"""Start a run in a new folder."""
		check_new(folder)
		data = Joined.of(data)
		files = data_files(data.dataset, initial)
		run = settings.run_number(files[DATA], files.get(INITIAL, ""))
		disk = Disk(folder, disk_limit(folder, settings.max_disk))
		order = ResultWriter(folder, data, run).order
		self = cls(folder, data, settings, run, disk, order)
		try:
			with _failures():
				folder.mkdir(parents=True, exist_ok=True)
				for name, text in files.items():
					write_text(folder / name, text, disk.write)
				self._create_first()
		except BaseException:
			with suppress(OSError):  # the folder was empty before
				for path in folder.iterdir():
					path.unlink()
			raise
		return self

	@classmethod
	def _again(
		cls, folder: Path, data: Joined | Dataset, settings: Settings, run: Run
	) -> Self:
		"""A store for a run that goes on."""
		disk = Disk(folder, 0)
		disk.limit = disk_limit(folder, settings.max_disk, disk.used)
		order = run._records(SCORES, PATTERNS).order
		run.close()
		return cls(folder, Joined.of(data), settings, run.number, disk, order)

	def _describe(
		self, state: str, reason: str = "", progress: Progress | None = None
	) -> None:
		"""Write ``run.txt``."""
		text = run_text(self.run, self.settings, state, reason, progress)
		_replace_text(self.folder / RUN, text)

	def _remove(self, *suffixes: str) -> None:
		"""Remove the files whose names end so."""
		for path in self.folder.iterdir():
			if path.name.endswith(suffixes):
				path.unlink()

	def _room(self, needed: int) -> bool:
		"""Whether there is room for this many more bytes."""
		free = shutil.disk_usage(self.folder).free
		return needed <= min(self._disk.limit - self._disk.used, free)

	def _replace_files(
		self,
		out: ResultWriter,
		state: str,
		reason: str,
		progress: Progress,
		keep: Sequence[str] = (),
	) -> None:
		"""Write ``run.txt`` to the final files, and the checkpoint with which
		:func:`settle` puts them all in place, now or when the run is resumed. Of the
		other files, it leaves those with the data and those to ``keep``."""
		text = run_text(self.run, self.settings, state, reason, progress)
		write_text(out.path(RUN), text, self._disk.write)
		_sync_folder(self.folder)
		lines = [("number", f"{self.run:016x}"), ("state", FINISHING)]
		lines += [("keep", name) for name in (DATA, INITIAL, LABELS, *keep, *out.names)]
		_replace_text(self.folder / CHECKPOINT, format_text("checkpoint", lines))


class DiskStore(FolderStore):
	"""Keeps the instance lists, and everything else that a search of one size after
	another needs to go on later, in a results folder."""

	def _begin(self) -> None:
		self._last: InstanceFile | None = None
		"""The instances of the last finished size."""
		self._new: InstanceWriter | None = None
		self._size = -1
		self._lengths: dict[str, int] = {}
		self._growing = [GRAPHS, SCORES]
		if self.settings.extension_graph:
			self._growing += LINKS
		if self.settings.importance:
			self._growing.append(IMPORTANCE)
		if len(self._joined) > 1:
			self._growing.append(SUPPORT)

	# -- starting -----------------------------------------------------------------

	def _create_first(self) -> None:
		folder, disk = self.folder, self._disk
		write_text(folder / GRAPHS, graphs_head(self._data), disk.write)
		kinds = {
			SCORES: PATTERNS,
			**LINKS,
			IMPORTANCE: IMPORTANCES,
			SUPPORT: SUPPORTS,
		}
		for name, kind in kinds.items():
			if name in self._growing:
				with open(folder / name, "wb") as f:
					disk.write(f, header(kind, self.run, self._order))
					sync(f)
		for name in self._growing:
			self._lengths[name] = (folder / name).stat().st_size
		self._describe(RUNNING)
		first = Level(-1, [], [], {}, 0, Progress(0, (), ()), {})
		self._write_checkpoint(first, self._lengths)

	@classmethod
	def resume(
		cls, folder: Path, data: Joined | Dataset, settings: Settings, run: Run
	) -> DiskStore:
		"""Go on with a stopped ``run`` in its folder. ``settings`` are its settings,
		with the limits to use from now on."""
		self = cls._again(folder, data, settings, run)
		with _failures():
			self._undo()
			for size, path in size_files(folder).items():
				if size < self._size and settings.save_instances != "all":
					path.unlink()
			self._disk.measure()
			self._describe(RUNNING)
		if self._size >= 0:
			self._last = InstanceFile(folder / size_file(self._size), run.number)
		return self

	# -- the instances ------------------------------------------------------------

	def start(self, size: int) -> None:
		if size != self._size + 1:
			raise MiningError("the search was interrupted; resume it from its folder")
		with _failures():
			self._new = InstanceWriter(
				self.folder / (size_file(size) + PART),
				self.run,
				self._width,
				self._order,
				self._disk.write,
			)

	def save(self, number: int, pattern: Graph, instances: InstanceList) -> None:
		with _failures():
			self._new.add(number, *self._packer.pack(pattern, instances))

	def load(self, number: int, pattern: Graph) -> InstanceList:
		if self._new is not None and number in self._new.records:
			return self._packer.unpack(pattern, *self._new.load(number))
		record = self._last.record(number)
		return self._packer.unpack(
			pattern, record.per_instance, self._last.numbers(record)
		)

	def fits(self, numbers: int) -> bool:
		"""Whether there is room for this many more instance numbers."""
		return self._room(numbers * self._width)

	# -- finishing a size ---------------------------------------------------------

	def commit(self, level: Level) -> None:
		folder, name = self.folder, size_file(level.size)
		wanted = {*level.progress.top}
		if self.settings.extension_graph:
			wanted.update(p.id for p in level.patterns)
		with _failures():
			new, self._new = self._new, None
			new.close()
			os.replace(new.path, folder / name)
			chosen = size_file(level.size, "chosen")
			kept = [p for p in level.patterns if p.id in wanted]
			self._result.chosen(kept, chosen + PART)
			os.replace(folder / (chosen + PART), folder / chosen)
			lengths = self._append(level)
			_sync_folder(folder)
			self._write_checkpoint(level, lengths)
		self._size, self._lengths = level.size, lengths
		if self._last is not None:
			self._last.close()
		self._last = InstanceFile(folder / name, self.run)
		self._clean_up(level.size - 1, wanted)
		self._disk.measure()

	def _append(self, level: Level) -> dict[str, int]:
		"""Add a size to the growing files. Returns their new lengths."""
		blocks = list(pattern_blocks(level.patterns, self._lengths[GRAPHS]))
		backward = sorted((child, parent) for parent, child in level.links)
		added = {
			GRAPHS: b"".join([block for block, _ in blocks]),
			SCORES: pack_records(PATTERNS, [r for _, r in blocks], self._order),
		}
		if self.settings.extension_graph:
			for (name, kind), links in zip(
				LINKS.items(), (level.links, backward), strict=True
			):
				added[name] = pack_records(kind, links, self._order)
		if self.settings.importance:
			values = [(p.id, p.importance) for p in level.patterns]
			added[IMPORTANCE] = pack_records(IMPORTANCES, values, self._order)
		if len(self._joined) > 1:
			counts = [(p.id, p.num_graphs) for p in level.patterns]
			added[SUPPORT] = pack_records(SUPPORTS, counts, self._order)
		for name, data in added.items():
			with open(self.folder / name, "ab") as f:
				self._disk.write(f, data)
				sync(f)
		return {name: self._lengths[name] + len(data) for name, data in added.items()}

	def _write_checkpoint(self, level: Level, lengths: dict[str, int]) -> None:
		def numbers(xs: Sequence[int]) -> str:
			return " ".join(map(str, xs))

		lines = [
			("number", f"{self.run:016x}"),
			("state", RUNNING),
			*progress_lines(level.progress),
			("next", level.next_id),
			*(("length", f"{name} {n}") for name, n in lengths.items()),
			*([] if level.beam is None else [("beam", numbers(level.beam))]),
			*(("smallest", numbers((i, *key))) for i, key in level.smallest.items()),
			*(
				("automorphisms", " / ".join([str(i), *map(numbers, found)]))
				for i, found in level.generators.items()
			),
		]
		_replace_text(self.folder / CHECKPOINT, format_text("checkpoint", lines))

	def _clean_up(self, size: int, wanted: set[int]) -> None:
		"""Remove the instances of a size that has been extended, or keep those of the
		``wanted`` patterns. What cannot be removed now is removed at the end."""
		path = self.folder / size_file(size)
		if not path.exists():
			return
		with suppress(OSError, DiskError):
			if self.settings.save_instances != "all":
				path.unlink()
			elif not self.settings.extension_graph:
				self._keep_only(path, wanted, PART)
				os.replace(path.with_name(path.name + PART), path)

	def _keep_only(self, path: Path, wanted: set[int], suffix: str) -> None:
		"""Copy the lists of the ``wanted`` patterns to a file with ``suffix``."""
		join([path], self.run, self._result, wanted.__contains__, path.name + suffix)

	def abandon(self) -> None:
		if self._new is not None:
			self._new.abandon()
			self._new = None
		with suppress(OSError):
			self._undo()
			self._disk.measure()

	def _undo(self) -> None:
		"""Remove whatever came after the checkpoint in the folder, which may be newer
		than what this object knows if it was interrupted."""
		path = self.folder / CHECKPOINT
		if _state(path) == FINISHING:
			return
		checkpoint = Checkpoint(path, self.settings.theoretical)
		self._size, self._lengths = checkpoint.size, checkpoint.lengths
		self._remove(PART, FINAL)
		for kind in ("size", "chosen"):
			for size, path in size_files(self.folder, kind).items():
				if size > self._size:
					path.unlink()
		for name, length in self._lengths.items():
			path = self.folder / name
			size = path.stat().st_size
			if size < length:
				raise MiningError(f"{path} is damaged: it ends too early")
			if size > length:
				os.truncate(path, length)

	# -- the end ------------------------------------------------------------------

	def stop(self, reason: str, progress: Progress) -> None:
		"""Leave a run that can be resumed."""
		with suppress(OSError):  # it can be resumed without knowing why it stopped
			self._describe(STOPPED, reason, progress)
		self.close()

	def close(self) -> None:
		if self._last is not None:
			self._last.close()
			self._last = None

	def finish(
		self,
		reason: str,
		progress: Progress,
		patterns: Sequence[MinedPattern],
		links: Sequence[tuple[int, int]] | None,
	) -> None:
		"""Turn the files of the search into those of a finished run, which keeps
		``patterns``, sorted by ID."""
		folder, save = self.folder, self.settings.save_instances
		out = ResultWriter(
			folder, self._joined, self.run, self._order, self._disk.write, FINAL
		)
		self.close()
		try:
			with _failures():
				self._disk.measure()
				out.patterns(patterns, self.settings.importance)
				if links is not None:
					out.links(links)
				if save != "none":
					out.chosen(patterns)
				keep = []
				if save == "all":
					keep = self._final_instances(out, patterns)
				self._replace_files(out, FINISHED, reason, progress, keep)
		except BaseException:
			with suppress(OSError):
				self._undo()
			raise
		with _failures():
			settle(folder)

	def _final_instances(
		self, out: ResultWriter, patterns: Sequence[MinedPattern]
	) -> list[str]:
		"""Write the final files with every instance. Returns the names of files that
		can stay as they are."""
		wanted = {p.id for p in patterns}
		files = size_files(self.folder)
		if self.settings.combine:
			before = self._disk.used
			try:
				join(files.values(), self.run, out, wanted.__contains__)
				return []
			except DiskError as exc:
				self._disk.used = before
				out.names.remove(ALL)
				warnings.warn(
					f"the instance files were not combined: {exc}", stacklevel=5
				)
		sizes = sorted({p.size for p in patterns})
		if self.settings.extension_graph:
			return [files[size].name for size in sizes]
		for size in sizes:
			path = files[size]
			join([path], self.run, out, wanted.__contains__, path.name)
		return []


def _state(checkpoint: Path) -> str:
	return dict(read_text(checkpoint, "checkpoint")).get("state", "")


def is_settling(folder: Path) -> bool:
	"""Whether new files are ready to replace the others."""
	path = folder / CHECKPOINT
	return path.is_file() and _state(path) == FINISHING


def settle(folder: Path) -> None:
	"""Put the final files in place and remove the rest, as the checkpoint says."""
	lines = read_text(folder / CHECKPOINT, "checkpoint")
	keep = [value for key, value in lines if key == "keep"]
	for name in keep:
		final = folder / (name + FINAL)
		if final.exists():
			os.replace(final, folder / name)
	for path in _own_files(folder):
		if path.name not in keep:
			path.unlink()
	_sync_folder(folder)
	(folder / CHECKPOINT).unlink()
	_sync_folder(folder)


def _own_files(folder: Path) -> Iterator[Path]:
	"""The files that a run made, other than the checkpoint."""
	fixed = {GRAPHS, SCORES, IMPORTANCE, SUPPORT, CHOSEN, *LINKS}
	fixed |= {SEARCH, SEARCH_GRAPHS}
	for kind in ("size", "chosen", LISTS):
		fixed.update(path.name for path in size_files(folder, kind).values())
	for path in list(folder.iterdir()):
		if path.name in fixed or path.name.endswith((PART, FINAL)):
			yield path


def open_stopped(folder: Path) -> Run | None:
	"""A run that can go on, or ``None`` after completing one that was only writing its
	results."""
	at = folder / CHECKPOINT
	if at.is_file() and _state(at) == FINISHING:
		settle(folder)
		with Run(folder) as run:
			if run.complete:
				return None
	run = Run(folder)
	if run.unfinished:
		return run
	state = "finished" if run.complete else "ran in memory, so it cannot be resumed"
	raise MiningError(f"the run in {folder} {'is ' if run.complete else ''}{state}")

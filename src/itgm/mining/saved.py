"""Results folders: writing one, and reading it again.

=========================================  ========================================
File                                       Contents
=========================================  ========================================
``data.itgm``, ``data.labels``             the data graph, or the graphs of a
                                           collection, and their label names
``initial.itgm``                           the patterns that the search started from, if
                                           it was given any
``patterns.itgm``                          the graph of every saved pattern
``patterns.bin``                           a record for each: its ID, where its
                                           graph is in ``patterns.itgm`` and how
                                           long that is, the number of instances,
                                           L(H), L(D | H), its size, and its flags:
                                           1 if its chosen instances are proven
                                           best, plus 2 if a ``filter`` hid it
``chosen.instances.bin``                   the disjoint instances behind each score
``size-0001.instances.bin``, ...           every instance of each pattern, if asked
or ``all.instances.bin``                   for, by size or all together
``children.bin``, ``parents.bin``          the extension graph, if asked for: pairs
                                           of parent and child, sorted by parent in
                                           one file; pairs of child and parent,
                                           sorted by child, in the other
``importance.bin``                         if the search had an ``importance``
                                           function: each pattern's ID and what
                                           the function returned
``graphs.bin``                             for a collection: each pattern's ID and how
                                           many graphs have an instance of it
``run.txt``                                the settings, how far the search got and
                                           why it ended
=========================================  ========================================

The instance files number the vertices of a collection in one sequence, those of graph
0 first, and so the edges.

:mod:`~itgm.mining.binary` describes the ``.bin`` files. Lengths are written as 8-byte
floating-point numbers, which hold every whole number of bits exactly.

While a run is going on, or when it stopped early, the folder also has a
``checkpoint.txt`` (see :mod:`~itgm.mining.disk`). Everything here can read it then too:
it has every pattern found so far, and nothing of the size that was not finished.
A search that extends one pattern at a time has a ``search.txt`` and two other kinds of
files instead (see :mod:`~itgm.mining.spilling`).
"""

from __future__ import annotations

import io
import os
import re
import shutil
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import replace
from functools import cached_property
from pathlib import Path
from typing import IO

from itgm.compression import Instance
from itgm.errors import FormatError, GraphError, MiningError
from itgm.graphs import Dataset, Graph, LabelMaps, Part
from itgm.io import (
	read_dataset,
	write_collection_instances,
	write_dataset,
	write_instances,
	write_label_maps,
)
from itgm.io.native import format_dataset, graph_lines
from itgm.mining.binary import (
	CHILDREN,
	IMPORTANCES,
	MACHINE,
	PARENTS,
	PATTERNS,
	SUPPORTS,
	InstanceFile,
	InstanceWriter,
	RecordFile,
	RowPacker,
	Write,
	_write,
	copy_lists,
	number_width,
	sync,
	write_records,
)
from itgm.mining.joined import Joined
from itgm.mining.result import (
	ExtensionGraph,
	MinedPattern,
	MiningResult,
	Origin,
	Progress,
	SizeCount,
)
from itgm.mining.settings import Settings
from itgm.mining.state import SEARCH
from itgm.mining.store import InstanceList

DATA, INITIAL, LABELS, RUN, CHECKPOINT = (
	"data.itgm",
	"initial.itgm",
	"data.labels",
	"run.txt",
	"checkpoint.txt",
)
GRAPHS, SCORES = "patterns.itgm", "patterns.bin"
LINKS = {"children.bin": CHILDREN, "parents.bin": PARENTS}
IMPORTANCE, SUPPORT = "importance.bin", "graphs.bin"
OPTIMAL, HIDDEN = 1, 2
"""The flags in ``patterns.bin``."""
CHOSEN, ALL = "chosen.instances.bin", "all.instances.bin"
FINAL, PART = ".final", ".part"

RUNNING, STOPPED, FINISHED = "running", "stopped", "finished"
FINISHING = "finishing"

LISTS = "lists"
"""The kind of numbered files with the instances that a search one pattern at a time
still needs. The other kinds are ``size`` and ``chosen``, numbered by size."""

_SIZE_FILE = re.compile(r"(size|chosen|lists)-([0-9]{4,})\.instances\.bin")

Folder = str | os.PathLike


def size_file(size: int, kind: str = "size") -> str:
	return f"{kind}-{size:04d}.instances.bin"


def size_files(folder: Path, kind: str = "size") -> dict[int, Path]:
	"""The instance files that hold one size each, by size."""
	found = {}
	for path in folder.iterdir():
		match = _SIZE_FILE.fullmatch(path.name)
		if match and match[1] == kind:
			found[int(match[2])] = path
	return dict(sorted(found.items()))


# -- text files -------------------------------------------------------------------


def format_text(kind: str, lines: Iterable[tuple[str, object]]) -> str:
	return "".join(
		[f"itgm {kind} 1\n", *(f"{k} {v}".rstrip() + "\n" for k, v in lines)]
	)


def read_text(path: Path, kind: str) -> list[tuple[str, str]]:
	"""The ``(key, value)`` lines of ``run.txt`` or ``checkpoint.txt``."""
	lines = path.read_text(encoding="utf-8").splitlines()
	head = lines[0].split() if lines else []
	if head[:2] != ["itgm", kind] or len(head) != 3:
		raise FormatError(f"{path} is not an ITGM {kind} file")
	if head[2] != "1":
		raise FormatError(
			f"{path} has format version {head[2]}, but this version of itgm reads "
			"version 1"
		)
	pairs = (line.partition(" ") for line in lines[1:])
	return [(key, value) for key, _, value in pairs]


def progress_lines(progress: Progress) -> list[tuple[str, object]]:
	return [
		("uncompressed", repr(progress.uncompressed)),
		*(("size", f"{i} {p} {n}") for i, (p, n) in enumerate(progress.sizes)),
		("top", " ".join(map(str, progress.top))),
	]


def parse_progress(lines: Sequence[tuple[str, str]], theoretical: bool) -> Progress:
	values = dict(lines)
	return Progress(
		uncompressed=(float if theoretical else int)(values["uncompressed"]),
		sizes=tuple(
			SizeCount(*map(int, value.split()[1:]))
			for key, value in lines
			if key == "size"
		),
		top=tuple(map(int, values["top"].split())),
	)


def run_text(
	run: int,
	settings: Settings,
	state: str,
	reason: str = "",
	progress: Progress | None = None,
) -> str:
	return format_text(
		"run",
		[
			("number", f"{run:016x}"),
			*settings.values().items(),
			("state", state),
			("reason", reason),
			*(progress_lines(progress) if progress else ()),
		],
	)


# -- writing ----------------------------------------------------------------------


def check_new(folder: Path) -> None:
	"""Refuse a folder that has something in it."""
	if (folder / CHECKPOINT).exists() or (folder / SEARCH).exists():
		raise MiningError(
			f"{folder} already holds a run that can be resumed; resume it or choose "
			"another folder"
		)
	if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
		raise MiningError(f"{folder} is not empty; choose a new folder")


def write_text(path: Path, text: str, write: Write = _write) -> None:
	with open(path, "wb") as f:
		write(f, text.encode())
		sync(f)


def data_files(data: Dataset, initial: Sequence[Graph] = ()) -> dict[str, str]:
	"""The text of ``data.itgm`` and, if there are any, of ``initial.itgm`` and
	``data.labels``."""
	files = {DATA: format_dataset(data)}
	if initial:
		files[INITIAL] = format_dataset(Dataset(initial))
	if any(data.label_maps.get(part) is not None for part in Part):
		text = io.StringIO()
		write_label_maps(data.label_maps, text)
		files[LABELS] = text.getvalue()
	return files


def graphs_head(data: Graph) -> str:
	"""The first lines of ``patterns.itgm``."""
	a = data.alphabets
	return f"itgm dataset 1\nalphabets {a.vertex} {a.undirected} {a.directed}\n"


def pattern_blocks(
	patterns: Iterable[MinedPattern], position: int
) -> Iterator[tuple[bytes, tuple]]:
	"""What to add to ``patterns.itgm``, which is ``position`` bytes long, and the
	record in ``patterns.bin``, for each pattern."""
	for p in patterns:
		name = f"# pattern {p.id}\n".encode()
		text = ("\n".join(graph_lines(p.graph)) + "\n").encode()
		record = (
			p.id,
			position + len(name),
			len(text),
			p.num_instances,
			p.pattern_length,
			p.data_length,
			p.size,
			OPTIMAL * p.optimal | HIDDEN * p.hidden,
		)
		position += len(name) + len(text)
		yield name + text, record


class ResultWriter:
	"""Writes the files of a finished run. ``suffix`` is added to their names, which
	are collected in :attr:`names` without it."""

	def __init__(
		self,
		folder: Path,
		data: Joined,
		run: int,
		order: str = MACHINE,
		write: Write = _write,
		suffix: str = "",
	) -> None:
		self.folder, self.run, self.order = folder, run, order
		self.data, self.collection = data.graph, len(data) > 1
		self.write, self.suffix = write, suffix
		self.packer = RowPacker(self.data)
		self.names: list[str] = []

	def path(self, name: str) -> Path:
		self.names.append(name)
		return self.folder / (name + self.suffix)

	def instance_file(self, name: str) -> InstanceWriter:
		width = number_width(self.data)
		return InstanceWriter(self.path(name), self.run, width, self.order, self.write)

	def patterns(self, patterns: Sequence[MinedPattern], importance: bool) -> None:
		"""Write the graphs and scores of ``patterns``, sorted by ID, and with
		``importance``, theirs."""
		records = []
		with open(self.path(GRAPHS), "wb") as f:
			head = graphs_head(self.data).encode()
			self.write(f, head)
			for block, record in pattern_blocks(patterns, len(head)):
				self.write(f, block)
				records.append(record)
			sync(f)
		self._records(SCORES, PATTERNS, records)
		if importance:
			values = [(p.id, p.importance) for p in patterns]
			self._records(IMPORTANCE, IMPORTANCES, values)
		if self.collection:
			counts = [(p.id, p.num_graphs) for p in patterns]
			self._records(SUPPORT, SUPPORTS, counts)

	def _records(self, file: str, name: bytes, records: Sequence[tuple]) -> None:
		with open(self.path(file), "wb") as f:
			write_records(f, name, self.run, records, self.order, self.write)
			sync(f)

	def links(self, links: Sequence[tuple[int, int]]) -> None:
		backward = sorted((child, parent) for parent, child in links)
		for (file, name), records in zip(LINKS.items(), (links, backward), strict=True):
			self._records(file, name, records)

	def lists(
		self,
		name: str,
		patterns: Iterable[MinedPattern],
		load: Callable[[MinedPattern], InstanceList],
	) -> None:
		"""Write an instance file."""
		dest = self.instance_file(name)
		try:
			for p in patterns:
				dest.add(p.id, *self.packer.pack(p.graph, load(p)))
		except BaseException:
			dest.abandon()
			raise
		dest.close()

	def instances(
		self,
		patterns: Sequence[MinedPattern],
		load: Callable[[MinedPattern], InstanceList],
		combine: bool,
	) -> None:
		"""Write every instance of ``patterns``, by size or all together."""
		if combine:
			self.lists(ALL, patterns, load)
			return
		for size in sorted({p.size for p in patterns}):
			self.lists(size_file(size), [p for p in patterns if p.size == size], load)

	def chosen(self, patterns: Iterable[MinedPattern], name: str = CHOSEN) -> None:
		self.lists(name, patterns, chosen_list)


def chosen_list(p: MinedPattern) -> InstanceList:
	rows = ((*x.vertices, *x.edges) for x in p.instances or ())
	return InstanceList(p.graph.num_vertices, p.graph.num_edges(), rows)


def saved_patterns(result: MiningResult) -> list[MinedPattern]:
	"""The patterns that a folder keeps, by ID."""
	if result.extension_graph is not None:
		return list(result.extension_graph.patterns)
	return sorted(result.patterns, key=lambda p: p.id)


def save_result(result: MiningResult, folder: Folder) -> None:
	"""Write the result of a search in memory to a new folder."""
	folder = Path(folder)
	check_new(folder)
	origin, settings = result._origin, result._origin.settings
	files = data_files(origin.data.dataset, origin.initial)
	run = settings.run_number(files[DATA], files.get(INITIAL, ""))
	state = FINISHED if result.complete else STOPPED
	text = run_text(run, settings, state, result.stopped, origin.progress)
	folder.mkdir(parents=True, exist_ok=True)
	for name, content in files.items():
		write_text(folder / name, content)
	out = ResultWriter(folder, origin.data, run)
	patterns = saved_patterns(result)
	out.patterns(patterns, settings.importance)
	if result.extension_graph is not None:
		out.links(result.extension_graph.links)
	if settings.save_instances != "none":
		out.chosen(patterns)
	if settings.save_instances == "all":

		def load(p: MinedPattern) -> InstanceList:
			return origin.load(p.id)

		out.instances(patterns, load, settings.combine)
	write_text(folder / RUN, text)  # last: without it, the folder is not a run


# -- reading ----------------------------------------------------------------------


class Checkpoint:
	"""How far a run on disk that has not finished is, from ``checkpoint.txt``."""

	def __init__(self, path: Path, theoretical: bool) -> None:
		lines = read_text(path, "checkpoint")
		try:
			values = dict(lines)
			self.run = int(values["number"], 16)
			self.state = values["state"]
			self.keep = [value for key, value in lines if key == "keep"]
			if self.state == FINISHING:
				return
			self.progress = parse_progress(lines, theoretical)
			self.next_id = int(values["next"])
			self.lengths = {
				name: int(length)
				for name, length in (
					value.split() for key, value in lines if key == "length"
				)
			}
			self.beam: set[int] | None = None
			"""In a beam search, the patterns of the last size to extend."""
			if "beam" in values:
				self.beam = {*map(int, values["beam"].split())}
			self.smallest = {}
			self.generators: dict[int, list[tuple[int, ...]]] = {}
			for key, value in lines:
				if key == "smallest":
					number, *numbers = map(int, value.split())
					self.smallest[number] = tuple(numbers)
				elif key == "automorphisms":
					first, *parts = value.split(" / ")
					self.generators[int(first)] = [
						tuple(map(int, part.split())) for part in parts
					]
		except (KeyError, ValueError) as exc:
			raise FormatError(f"{path} is damaged: {exc!r}") from None

	@property
	def size(self) -> int:
		"""The last size that was finished, or -1."""
		return len(self.progress.sizes) - 1


class Run:
	"""A results folder, open for reading. It closes its files when used in a ``with``
	statement.

	Opening it reads the data graph but no patterns or instances, which are read when
	they are asked for.
	"""

	def __init__(self, folder: Folder) -> None:
		self.folder = Path(folder)
		path = self.folder / RUN
		if not path.is_file():
			raise MiningError(f"{self.folder} holds no saved run: it has no {RUN}")
		self._files: dict[Path, RecordFile] = {}
		self._graphs: IO[bytes] | None = None
		lines = read_text(path, "run")
		values = dict(lines)
		try:
			self.settings = Settings.parse(values)
			"""What the search was asked for."""
			self.number = int(values["number"], 16)
			"""The run number."""
			self.state = values["state"]
			self.stopped = values["reason"]
			"""Why the search ended."""
			at = self.folder / CHECKPOINT
			self.checkpoint = None
			if at.is_file():
				self.checkpoint = Checkpoint(at, self.settings.theoretical)
				if self.checkpoint.run != self.number:
					raise FormatError(f"{at} belongs to another run")
				if self.checkpoint.state == FINISHING:
					raise MiningError(
						f"the run in {self.folder} was stopped while it wrote its "
						"results; resume it to finish"
					)
				self.progress = self.checkpoint.progress
			else:
				self.progress = parse_progress(lines, self.settings.theoretical)
		except (FormatError, MiningError):
			raise
		except (KeyError, ValueError) as exc:
			raise FormatError(f"{path} is damaged: {exc!r}") from None
		names = self.folder / LABELS
		self.dataset: Dataset = read_dataset(
			self.folder / DATA, labels=names if names.is_file() else None
		)
		"""The data graphs with their label names."""
		self.joined = Joined(self.dataset)
		self.initial_patterns: tuple[Graph, ...] = ()
		"""The patterns that the search started from, if it was given any."""
		if self.settings.initial_patterns:
			self.initial_patterns = tuple(read_dataset(self.folder / INITIAL))
		self._packer = None

	# -- closing ------------------------------------------------------------------

	def close(self) -> None:
		for f in self._files.values():
			f.close()
		self._files.clear()
		if self._graphs is not None:
			self._graphs.close()
			self._graphs = None

	def __enter__(self) -> Run:
		return self

	def __exit__(self, *_) -> None:
		self.close()

	# -- the run ------------------------------------------------------------------

	@property
	def data(self) -> Graph:
		"""The data graph. The graphs of a collection are side by side in it, with the
		numbers that :meth:`instances` and :meth:`chosen` use."""
		return self.joined.graph

	@property
	def collection(self) -> bool:
		"""Whether the data has several graphs."""
		return len(self.dataset) > 1

	@property
	def label_maps(self) -> LabelMaps:
		return self.dataset.label_maps

	@property
	def complete(self) -> bool:
		"""Whether the search did all that it was asked for."""
		return self.state == FINISHED

	@property
	def unfinished(self) -> bool:
		"""Whether the run can be resumed."""
		return self.checkpoint is not None or (self.folder / SEARCH).is_file()

	@property
	def uncompressed(self) -> int | float:
		""":math:`L(D)`, in bits."""
		return self.progress.uncompressed

	@property
	def sizes(self) -> tuple[SizeCount, ...]:
		"""How many patterns and instances of size ``0, 1, 2, ...`` were searched."""
		return self.progress.sizes

	def _records(self, file: str, name: bytes) -> RecordFile:
		path = self.folder / file
		if path not in self._files:
			length = None if self.checkpoint is None else self.checkpoint.lengths[file]
			self._files[path] = RecordFile(path, name, self.number, length)
		return self._files[path]

	def _instances(self, path: Path) -> InstanceFile:
		if path not in self._files:
			self._files[path] = InstanceFile(path, self.number)
		return self._files[path]  # type: ignore[return-value]

	# -- patterns -----------------------------------------------------------------

	def _pattern(self, record: tuple) -> MinedPattern:
		number, position, length, count, pattern, data, size, flags = record
		if self._graphs is None:
			self._graphs = open(self.folder / GRAPHS, "rb")
		self._graphs.seek(position)
		text = self._graphs.read(length)
		try:
			graph = read_dataset(io.StringIO(graphs_head(self.data) + text.decode()))[0]
		except (GraphError, UnicodeDecodeError) as exc:
			raise FormatError(
				f"{self.folder / GRAPHS} is damaged at pattern {number}: {exc}"
			) from None
		bits = float if self.settings.theoretical else int
		importance = None
		if self.settings.importance:
			records = self._records(IMPORTANCE, IMPORTANCES)
			importance = next((x for _, x in records.starting_with(number)), None)
			if importance is None:
				raise records.error(f"lacks pattern {number}")
		num_graphs = 1
		if self.collection:
			records = self._records(SUPPORT, SUPPORTS)
			num_graphs = next((x for _, x in records.starting_with(number)), 0)
			if not num_graphs:
				raise records.error(f"lacks pattern {number}")
		return MinedPattern(
			id=number,
			graph=graph,
			size=size,
			pattern_length=bits(pattern),
			data_length=bits(data),
			uncompressed=self.uncompressed,
			num_instances=count,
			optimal=bool(flags & OPTIMAL),
			instances=None,
			importance=importance,
			hidden=bool(flags & HIDDEN),
			num_graphs=num_graphs,
			joined=self.joined,
		)

	def __len__(self) -> int:
		"""The number of saved patterns."""
		return len(self._records(SCORES, PATTERNS))

	def patterns(self) -> Iterator[MinedPattern]:
		"""Every saved pattern, by ID, read one at a time."""
		for record in self._records(SCORES, PATTERNS):
			yield self._pattern(record)

	def last_patterns(self, count: int) -> list[MinedPattern]:
		"""The ``count`` patterns with the largest IDs."""
		records = self._records(SCORES, PATTERNS)
		total = len(records)
		return [self._pattern(records[i]) for i in range(total - count, total)]

	def pattern(self, number: int) -> MinedPattern:
		"""The pattern with this ID."""
		found = self._records(SCORES, PATTERNS).starting_with(number)
		for record in found:
			return self._pattern(record)
		raise MiningError(f"{self.folder} has no pattern {number}")

	@cached_property
	def top(self) -> tuple[MinedPattern, ...]:
		"""The best patterns, best first."""
		return tuple(self.pattern(number) for number in self.progress.top)

	# -- instances ----------------------------------------------------------------

	def _list(self, path: Path, p: MinedPattern) -> InstanceList | None:
		"""The list of a pattern in one file, or ``None`` if it is not there."""
		if not path.is_file():
			return None
		file = self._instances(path)
		record = file.record(p.id)
		if record is None:
			return None
		if self._packer is None:
			self._packer = RowPacker(self.data)
		numbers = file.numbers(record)
		try:
			return self._packer.unpack(p.graph, record.per_instance, numbers)
		except FormatError as exc:
			raise file.error(f"is damaged at pattern {p.id}: {exc}") from None

	def chosen(self, number: int) -> Sequence[Instance]:
		"""The disjoint instances behind the score of a pattern, with the numbers of
		:attr:`data`."""
		p = self.pattern(number)
		names = [CHOSEN] if self.checkpoint is None else [size_file(p.size, "chosen")]
		found = self._list(self.folder / names[0], p)
		if found is None:
			raise MiningError(
				f"the chosen instances of pattern {number} were not saved"
			)
		return found

	def chosen_by_graph(self, number: int) -> tuple[tuple[Instance, ...], ...]:
		"""The same for each graph of a collection, with that graph's own numbers."""
		return self.joined.split(self.chosen(number))

	def instances_by_graph(self, number: int) -> tuple[tuple[Instance, ...], ...]:
		"""What :meth:`instances` returns, for each graph of a collection and with that
		graph's own numbers."""
		return self.joined.split(self.instances(number))

	def instances(self, number: int) -> Sequence[Instance]:
		"""Every instance of a pattern, overlapping ones included. The search must have
		saved them, with ``save_instances="all"``."""
		p = self.pattern(number)
		for path in (
			self.folder / ALL,
			self.folder / size_file(p.size),
			*size_files(self.folder, LISTS).values(),
		):
			found = self._list(path, p)
			if found is not None:
				return found
		raise MiningError(
			f"the run did not save every instance of pattern {number}, only the chosen "
			'ones; that takes save_instances="all"'
			if self.settings.save_instances != "none"
			else f"the run did not save the instances of pattern {number}"
		)

	# -- the extension graph ------------------------------------------------------

	def _linked(self, file: str, number: int) -> list[int]:
		if not self.settings.extension_graph:
			raise MiningError(
				"the run did not save the extension graph; that takes "
				"extension_graph=True"
			)
		self.pattern(number)
		return [y for _, y in self._records(file, LINKS[file]).starting_with(number)]

	def children(self, number: int) -> list[int]:
		"""The IDs of the patterns one step larger."""
		return self._linked("children.bin", number)

	def parents(self, number: int) -> list[int]:
		"""The IDs of the patterns one step smaller."""
		return self._linked("parents.bin", number)

	# -- everything ---------------------------------------------------------------

	def links(self) -> list[tuple[int, int]]:
		"""Every ``(parent, child)`` pair, sorted."""
		return list(self._records("children.bin", CHILDREN))

	def with_instances(self, p: MinedPattern) -> MinedPattern:
		"""``p`` with its chosen instances, if the run saved them."""
		if self.settings.save_instances == "none" and not self.unfinished:
			return p
		return replace(p, instances=tuple(self.chosen(p.id)))

	def result(self) -> MiningResult:
		"""What :func:`~itgm.mining.miner.mine` returned."""
		folder = self.folder

		def load(number: int) -> Sequence[Instance]:
			with Run(folder) as run:
				return run.instances(number)

		graph = None
		if self.settings.extension_graph:
			patterns = [self.with_instances(p) for p in self.patterns()]
			graph = ExtensionGraph(patterns, self.links())
		return MiningResult(
			patterns=tuple(self.with_instances(p) for p in self.top),
			uncompressed=self.uncompressed,
			largest_size=len(self.sizes) - 1,
			complete=self.complete,
			stopped=self.stopped,
			sizes=self.sizes,
			extension_graph=graph,
			_origin=Origin(
				self.joined,
				self.settings,
				self.progress,
				folder,
				load,
				self.initial_patterns,
			),
		)

	def export(
		self, number: int, path: Folder, every: bool | None = None
	) -> list[Path]:
		"""Write a pattern to ``path`` with ``.itgm`` added, its label names to
		``.labels`` and its instances to ``.instances``, for the other tools.

		The instances are ``every`` one or only the chosen ones. By default they are
		all that the run saved. Returns the files written.
		"""
		p = self.pattern(number)
		if every is None:
			every = self.settings.save_instances == "all"
		instances = self.instances(number) if every else self.chosen(number)
		path = Path(path)
		files = [path.with_name(path.name + x) for x in (".itgm", ".instances")]
		maps = self.label_maps
		names = None
		if any(maps.get(part) is not None for part in Part):
			names = path.with_name(path.name + ".labels")
			files.append(names)
		write_dataset(Dataset(p.graph, maps), files[0], labels=names)
		if self.collection:
			write_collection_instances(self.joined.split(instances), files[1])
		else:
			write_instances(instances, files[1])
		return files


def open_run(folder: Folder) -> Run:
	"""Open a results folder that :func:`~itgm.mining.miner.mine` or
	:meth:`~itgm.mining.result.MiningResult.save` wrote::

		with open_run("results/") as run:
			best = run.top[0]
			for instance in run.chosen(best.id):
				...
	"""
	return Run(folder)


# -- combining and checking -------------------------------------------------------


def combine_run(folder: Folder) -> bool:
	"""Join the instance files of a finished run into one, ``all.instances.bin``.
	Returns whether there was anything to join. Raises
	:class:`~itgm.errors.MiningError` if the disk has no room for it.
	"""
	with Run(folder) as run:
		folder = run.folder
		if run.unfinished:
			raise MiningError(
				f"the run in {folder} has not finished, and needs its files as they "
				"are; resume it first"
			)
		files = list(size_files(folder).values())
		if not files:
			return False
		if not (folder / ALL).exists():
			needed = sum(path.stat().st_size for path in files)
			free = shutil.disk_usage(folder).free
			if needed > free:
				raise MiningError(
					f"the combined file needs {needed:,} bytes, but only {free:,} are "
					"free"
				)
			join(
				files,
				run.number,
				ResultWriter(folder, run.joined, run.number, suffix=PART),
			)
			os.replace(folder / (ALL + PART), folder / ALL)
	for path in files:
		path.unlink()
	return True


def join(
	files: Iterable[Path],
	run: int,
	out: ResultWriter,
	wanted: Callable[[int], bool] = lambda number: True,
	name: str = ALL,
) -> None:
	"""Copy the lists of the ``wanted`` patterns in ``files`` to one file. If that
	fails, nothing is left of it."""
	dest = None
	try:
		dest = out.instance_file(name)
		for path in files:
			with InstanceFile(path, run) as source:
				copy_lists(source, dest, wanted)
		dest.close()
	except BaseException:
		if dest is not None:
			dest.abandon()
		(out.folder / (name + out.suffix)).unlink(missing_ok=True)
		raise


def check_run(folder: Folder) -> list[str]:
	"""What is wrong with the files of a run: an empty list if they are all there,
	belong together and match their checksums."""
	problems: list[str] = []

	def attempt(action: Callable[[], object]) -> None:
		try:
			action()
		except OSError as exc:
			problems.append(f"{exc.filename}: {exc.strerror}")
		except (GraphError, MiningError) as exc:
			problems.append(str(exc))

	with Run(folder) as run:
		names = [DATA, INITIAL] if run.settings.initial_patterns else [DATA]
		texts = [(run.folder / name).read_text(encoding="utf-8") for name in names]
		if run.settings.run_number(*texts) != run.number:
			files = ", ".join(str(run.folder / name) for name in names)
			problems.append(f"{files} or the settings in {RUN} changed after the run")
		sizes: dict[int, MinedPattern] = {}

		def patterns() -> None:
			problems.extend(run._records(SCORES, PATTERNS).check())
			if run.settings.importance:
				problems.extend(run._records(IMPORTANCE, IMPORTANCES).check())
			if run.collection:
				problems.extend(run._records(SUPPORT, SUPPORTS).check())
			sizes.update((p.id, p) for p in run.patterns())
			for p in sizes.values():
				most = min(len(run.dataset), p.num_instances)
				if run.collection and not 1 <= p.num_graphs <= most:
					problems.append(
						f"{run.folder / SUPPORT} says that {p.num_graphs} graphs have "
						f"pattern {p.id}, which cannot be"
					)
			missing = set(run.progress.top) - sizes.keys()
			if missing:
				problems.append(f"{SCORES} lacks pattern {min(missing)}")

		def links(file: str) -> None:
			records = run._records(file, LINKS[file])
			problems.extend(records.check())
			if any(x not in sizes for pair in records for x in pair):
				problems.append(
					f"{run.folder / file} names a pattern that is not saved"
				)

		def lists(path: Path) -> None:
			file = run._instances(path)
			problems.extend(file.check())
			for record in file:
				p = sizes.get(record.id)
				if p is None and path.name.startswith(LISTS):
					attempt(lambda record=record: file.numbers(record))
					continue
				if p is None:
					problems.append(
						f"{path} has instances of pattern {record.id}, "
						"which is not saved"
					)
					continue
				attempt(lambda p=p: run._list(path, p))

		attempt(patterns)
		if run.settings.extension_graph:
			for file in LINKS:
				attempt(lambda file=file: links(file))
		for path in instance_files(run):
			attempt(lambda path=path: lists(path))
	return problems


def instance_files(run: Run) -> list[Path]:
	"""The instance files that a run should have."""
	folder, save = run.folder, run.settings.save_instances
	if run.checkpoint is not None:
		last = run.checkpoint.size
		found = [
			path
			for kind in ("chosen", "size")
			for size, path in size_files(folder, kind).items()
			if size <= last
		]
		if last >= 0 and folder / size_file(last) not in found:
			found.append(folder / size_file(last))  # it is missing, and will be told
		return found
	if run.unfinished:
		return [folder / CHOSEN, *size_files(folder, LISTS).values()]
	found = [] if save == "none" else [folder / CHOSEN]
	if save == "all":
		if (folder / ALL).exists():
			return [*found, folder / ALL]
		found += [folder / size_file(size) for size in _saved_sizes(run)]
	return found


def _saved_sizes(run: Run) -> list[int]:
	return sorted({record[6] for record in run._records(SCORES, PATTERNS)})

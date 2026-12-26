"""The search for the patterns that compress a graph best.

:class:`Miner` searches one pattern size at a time (breadth-first search):
:meth:`Miner.step` extends every pattern of the last size by one edge or label, in
every way that occurs in the data, and scores the new patterns. :func:`mine` runs it to
the end.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from itgm.codes.config import CodeConfig
from itgm.compression import Method, Mode, Selection
from itgm.errors import DiskError, MiningError
from itgm.graphs import Dataset
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.mining.disk import DiskStore, open_stopped
from itgm.mining.duplicates import CHECKS
from itgm.mining.extend import Extender, Parent
from itgm.mining.hooks import (
	Candidate,
	Filter,
	Hooks,
	Importance,
	Status,
	Verdict,
	Watch,
)
from itgm.mining.places import Permutation, canonical_generators, edge_generators
from itgm.mining.result import (
	ExtensionGraph,
	MinedPattern,
	MiningResult,
	Origin,
	Progress,
	SizeCount,
)
from itgm.mining.saved import Run
from itgm.mining.scoring import RESCORED, TWO_STAGE, Scorer
from itgm.mining.settings import FUNCTIONS, Settings, check_int
from itgm.mining.store import InstanceList, Level, MemoryStore

MAX_INSTANCES = 1_000_000
"""How many instances one size may have, in memory, when :func:`mine` chooses the
largest size."""


@dataclass
class _Known:
	"""A pattern of the last size, to be extended."""

	number: int
	graph: Graph
	generators: list[Permutation] | None
	"""``None`` until they are needed, if they come from the canonical search."""


@dataclass(frozen=True)
class _Ranked:
	"""A pattern in the running for the top k."""

	pattern: MinedPattern
	smallest: tuple[int, ...]
	"""The key of its smallest instance."""

	@property
	def rank(self) -> tuple:
		"""Lower is better. Lengths and importances are rounded so that theoretical
		lengths, and what is worked out from them, can tie."""
		p = self.pattern
		key = (round(p.mdl, 6), p.size, self.smallest)
		return key if p.importance is None else (-float(f"{p.importance:.9g}"), *key)


class _Stopped(Exception):
	"""The ``watch`` function stopped the search inside a size."""


class _NewLevel:
	"""The size being built."""

	def __init__(self) -> None:
		self.known: list[_Known] = []
		self.ranked: list[_Ranked] = []
		self.links: set[tuple[int, int]] = set()
		self.extended = 0


class Miner:
	"""A breadth-first search, one pattern size at a time.

	The first :meth:`step` searches size 0, the single vertices, the next one size 1,
	the single edges and the vertices with two labels, and so on. The miner never
	decides how far to go, but a ``watch`` function can stop it: call :meth:`step` while
	:attr:`finished` is ``False``, :meth:`result` at any time, and :meth:`finish` at the
	end. The arguments are those of :func:`mine`; ``max_size`` is only written down for
	:func:`resume`."""

	def __init__(
		self,
		data: Graph | Dataset,
		top_k: int = 10,
		min_instances: int = 2,
		duplicates: str = "auto",
		automorphisms: str = "canonical",
		selection: str = TWO_STAGE,
		mode: Mode | str = Mode.LOSSLESS,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
		save_instances: str = "chosen",
		extension_graph: bool = False,
		output: str | os.PathLike | None = None,
		max_disk: int | None = None,
		combine: bool = False,
		max_size: int | None = None,
		importance: Importance | None = None,
		filter: Filter | None = None,
		watch: Watch | None = None,
	) -> None:
		if isinstance(data, Graph):
			data = Dataset(data)
		elif not isinstance(data, Dataset) or len(data) != 1:
			raise MiningError(
				f"the data must be a Graph, or a Dataset with one graph, got {data!r}"
			)
		graph = data[0]
		if graph_type is None:
			graph_type = graph.minimal_type()
		else:
			graph = graph.as_type(graph_type)
			data = Dataset(graph, data.label_maps)
		settings = Settings(
			graph_type=graph_type,
			top_k=top_k,
			min_instances=min_instances,
			duplicates=duplicates,
			automorphisms=automorphisms,
			selection=selection,
			mode=Mode.of(mode),
			config=config or CodeConfig(),
			theoretical=theoretical,
			save_instances=save_instances,
			extension_graph=extension_graph,
			max_size=max_size,
			max_disk=max_disk,
			combine=combine,
			importance=importance is not None,
			filter=filter is not None,
		)
		self._prepare(data, settings, Hooks(importance, filter, watch))
		if output is None:
			keep = "none"
			if save_instances == "all":
				keep = "all" if extension_graph else "best"
			self._store = MemoryStore(keep)
		else:
			self._folder = Path(output)
			self._store = DiskStore.create(self._folder, data, settings)

	def _prepare(self, data: Dataset, settings: Settings, hooks: Hooks) -> None:
		self.data, self.settings = data[0], settings
		self._hooks = hooks
		self.stopped = ""
		"""Why the ``watch`` function stopped the search, if it did."""
		self._dataset = data
		self._extender = Extender(self.data)
		self._scorer = Scorer(
			self.data,
			settings.mode,
			settings.graph_type,
			settings.config,
			settings.theoretical,
			settings.selection,
		)
		self._folder: Path | None = None
		self._level: list[_Known] = []
		self._best: list[_Ranked] = []
		self._patterns: list[MinedPattern] = []
		self._links: list[tuple[int, int]] = []
		self._sizes: tuple[SizeCount, ...] = ()
		self._next = 0

	@classmethod
	def _resumed(cls, run: Run, settings: Settings, hooks: Hooks) -> Miner:
		"""Go on with a stopped run."""
		self = cls.__new__(cls)
		self._prepare(run.dataset, settings, hooks)
		self._folder, checkpoint = run.folder, run.checkpoint
		self._sizes, self._next = run.sizes, checkpoint.next_id
		if self._sizes:
			# A theoretical length can differ in its last digit when worked out again.
			self._scorer.uncompressed = run.uncompressed
		self._best = [
			_Ranked(run.with_instances(p), checkpoint.smallest[p.id]) for p in run.top
		]
		if settings.extension_graph:
			self._patterns = [run.with_instances(p) for p in run.patterns()]
			self._links = run.links()
		if self._sizes:
			count = self._sizes[-1].patterns
			self._level = [
				_Known(p.id, p.graph, checkpoint.generators.get(p.id))
				for p in run.last_patterns(count)
			]
		self._store = DiskStore.resume(run.folder, run.dataset, settings, run)
		return self

	@property
	def size(self) -> int:
		"""The last size searched, or -1 before the first step."""
		return len(self._sizes) - 1

	@property
	def finished(self) -> bool:
		"""Whether there is nothing left to extend, or the search was stopped."""
		return self._exhausted or bool(self.stopped)

	@property
	def _exhausted(self) -> bool:
		return self.size >= 1 and not self._level

	def step(self) -> None:
		"""Search the next size. With an output folder, what was found is safe on the
		disk when this returns, and if it raises, the search is where it was before.

		If a ``watch`` function stops the search before the size is finished, nothing
		of that size is kept."""
		if self.finished:
			raise MiningError("the search is finished")
		to_extend = len(self._level)
		try:
			self._step()
		except _Stopped:
			self._store.abandon()
			return
		except BaseException:
			self._store.abandon()
			raise
		self._report("size", self.size, self._sizes[-1].patterns, to_extend, to_extend)

	def _report(
		self,
		event: str,
		size: int,
		found: int,
		extended: int,
		to_extend: int,
		pattern: MinedPattern | None = None,
	) -> None:
		"""Tell the ``watch`` function."""
		if self._hooks.watch is not None:
			seconds = time.monotonic() - self._hooks.started
			self._hooks.watch(
				Status(event, size, pattern, found, extended, to_extend, seconds, self)
			)

	def _report_within(
		self, new: _NewLevel, event: str, size: int, pattern: MinedPattern | None = None
	) -> None:
		"""Tell the ``watch`` function about a size that is not finished."""
		found = len(new.known)
		self._report(event, size, found, new.extended, len(self._level), pattern)
		if self.stopped:
			raise _Stopped

	def _stop(self, reason: str) -> None:
		# The reason is one line of run.txt.
		self.stopped = " ".join(str(reason).split()) or "it was stopped"

	def _step(self) -> None:
		size, new = self.size + 1, _NewLevel()
		self._store.start(size)
		if size == 0:
			for graph, instances in self._extender.single_vertices():
				self._add(new, size, graph, instances, edge_generators(graph))
		else:
			self._extend(new, size)
		if size == 1:
			for graph, instances in self._extender.single_edges():
				self._add(new, size, graph, instances, edge_generators(graph))
		best = self._rank(new)
		patterns = [x.pattern for x in new.ranked]
		links = sorted(new.links)
		counts = SizeCount(len(patterns), sum(p.num_instances for p in patterns))
		sizes = (*self._sizes, counts)
		next_id = self._next + len(patterns)
		self._store.commit(
			Level(
				size=size,
				patterns=patterns,
				links=links,
				generators={
					x.number: x.generators
					for x in new.known
					if x.generators is not None
				},
				next_id=next_id,
				progress=self._progress(sizes, best),
				smallest={x.pattern.id: x.smallest for x in best},
			)
		)
		if self.settings.extension_graph:
			self._patterns += patterns
			self._links += links
		self._sizes, self._next = sizes, next_id
		self._level, self._best = new.known, best

	def _next_counts(self) -> Iterator[tuple[Graph | None, int]]:
		"""The most instances of the next size that come from each pattern of the last
		one, and from the single edges."""
		if self.size < 0:
			yield None, sum(map(len, self._extender.vertex_labels))
			return
		if self.size == 0:
			yield None, self._extender.count_edges()
		for known in self._level:
			instances = self._store.load(known.number, known.graph)
			yield known.graph, self._extender.count(known.graph, instances)

	def count_next(self) -> int:
		"""The most instances that the patterns of the next size can have together.

		It is the number of ways to add one edge or label to an instance of the last
		size, so it can count an instance once for each step back from it.
		"""
		return sum(count for _, count in self._next_counts())

	def next_fits(self) -> bool:
		"""Whether there is sure to be room for the instances of the next size: within
		the disk limit, or without an output folder, :data:`MAX_INSTANCES`."""
		if self._folder is None:
			return self.count_next() <= MAX_INSTANCES
		# An instance takes a number for each vertex, and in the worst case, one for
		# each edge.
		most = max(map(len, self._extender.ends), default=1)
		parallel = self.data.minimal_type().multi
		numbers = 0
		for graph, count in self._next_counts():
			n, m = (0, 0) if graph is None else (graph.num_vertices, len(graph.edges))
			numbers += count * (max(n + most - 1, most) + (m + 1) * parallel)
		return self._store.fits(numbers)

	def _progress(self, sizes=None, best=None) -> Progress:
		return Progress(
			uncompressed=self._scorer.uncompressed,
			sizes=self._sizes if sizes is None else sizes,
			top=tuple(x.pattern.id for x in (self._best if best is None else best)),
		)

	def result(self, complete: bool | None = None, stopped: str = "") -> MiningResult:
		"""The best patterns so far. ``complete`` defaults to whether nothing is left to
		extend, and ``stopped``, which says why the search ended, to
		:attr:`stopped`."""
		graph, folder = None, self._folder
		if self.settings.extension_graph:
			graph = ExtensionGraph(self._patterns, self._links)

		def load(number: int):
			if folder is None:
				return self._store.load(number)
			with Run(folder) as run:
				return run.instances(number)

		progress = self._progress()
		return MiningResult(
			patterns=tuple(x.pattern for x in self._best),
			uncompressed=progress.uncompressed,
			largest_size=self.size,
			complete=self._exhausted if complete is None else complete,
			stopped=stopped or self.stopped,
			sizes=progress.sizes,
			extension_graph=graph,
			_origin=Origin(self._dataset, self.settings, progress, folder, load),
		)

	def finish(self, complete: bool | None = None, stopped: str = "") -> MiningResult:
		"""End the search and return its :meth:`result`.

		With an output folder, a ``complete`` search leaves only the files that were
		asked for, and cannot be resumed. Otherwise the folder keeps what :func:`resume`
		needs.
		"""
		result = self.result(complete, stopped)
		if self._folder is None:
			return result
		progress = result._origin.progress
		if result.complete:
			graph = result.extension_graph
			if graph is None:
				patterns, links = sorted(result.patterns, key=lambda p: p.id), None
			else:
				patterns, links = graph.patterns, graph.links
			try:
				self._store.finish(result.stopped, progress, patterns, links)
			except DiskError as exc:
				why = f"{exc} while writing the results"
				self._store.stop(why, progress)
				raise DiskError(
					f"{why}; the run can be resumed with a larger max_disk"
				) from None
		else:
			self._store.stop(result.stopped, progress)
		return result

	# -- the search ---------------------------------------------------------------

	def _extend(self, new: _NewLevel, size: int) -> None:
		"""Add every extension of the patterns of the last size to ``new``."""
		check = CHECKS[self.settings.duplicates]()
		lookup = self.settings.automorphisms == "lookup"
		links = self.settings.extension_graph
		# The ID of each pattern that the check knows, or None if it was dropped.
		ids: list[int | None] = []
		for known in self._level:
			instances = self._store.load(known.number, known.graph)
			if known.generators is None:
				known.generators = canonical_generators(known.graph)
			parent = Parent(self._extender, known.graph, instances, known.generators)
			check.start(parent)
			for extension in self._extender.extensions(parent):
				i = check.find(extension)
				if i is None:
					found = extension.collect()
					i = check.add(extension, found)
					if i == len(ids):
						number = self._add(new, size, extension.graph, found, None)
						ids.append(number)
						if lookup and number is not None:
							generators = extension.lookup_generators(found)
							new.known[-1].generators = generators
				if links and ids[i] is not None:
					new.links.add((known.number, ids[i]))
			self._store.drop(known.number)
			new.extended += 1
			self._report_within(new, "extended", size)

	def _add(
		self,
		new: _NewLevel,
		size: int,
		graph: Graph,
		instances: InstanceList,
		generators: list[Permutation] | None,
	) -> int | None:
		"""Score and keep a new pattern. Returns its ID, or ``None`` if it has too few
		instances or the filter prunes it."""
		if not self._scorer.has_disjoint(graph, instances, self.settings.min_instances):
			return None
		candidate = Candidate(self._scorer, self._dataset, graph, size, instances)
		verdict = self._hooks.verdict(candidate)
		if verdict is Verdict.PRUNE:
			return None
		number = self._next + len(new.known)
		self._store.save(number, graph, instances)
		new.known.append(_Known(number, graph, generators))
		pattern = MinedPattern(
			id=number,
			graph=graph,
			size=size,
			pattern_length=candidate.pattern_length,
			data_length=candidate.data_length,
			uncompressed=candidate.uncompressed,
			num_instances=len(instances),
			optimal=candidate.optimal,
			instances=candidate.instances,
			importance=self._hooks.importance(candidate),
			hidden=verdict is Verdict.HIDE,
		)
		smallest = self._extender.key(graph, *instances.row(0))
		new.ranked.append(_Ranked(pattern, smallest))
		self._report_within(new, "pattern", size, pattern)
		return number

	def _rank(self, new: _NewLevel) -> list[_Ranked]:
		"""The top k with the patterns of a new size, whose instances are still in the
		store. The best of them are scored again if the selection has two stages."""
		if self._scorer.two_stage:
			shown = [i for i, x in enumerate(new.ranked) if not x.pattern.hidden]
			order = sorted(shown, key=lambda i: new.ranked[i].rank)
			for i in order[: max(RESCORED, self.settings.top_k)]:
				x = new.ranked[i]
				instances = self._store.load(x.pattern.id, x.pattern.graph)
				s: Selection = self._scorer.select(
					x.pattern.graph, instances, Method.AUTO
				)
				candidate = Candidate(
					self._scorer,
					self._dataset,
					x.pattern.graph,
					x.pattern.size,
					instances,
					s,
				)
				pattern = replace(
					x.pattern,
					data_length=s.length,
					instances=s.instances,
					optimal=s.optimal,
					importance=self._hooks.importance(candidate),
				)
				new.ranked[i] = _Ranked(pattern, x.smallest)
		worthy = [
			x
			for x in new.ranked
			if not x.pattern.hidden
			and (self.settings.importance or x.pattern.bits_saved > 0)
		]
		return sorted([*self._best, *worthy], key=lambda x: x.rank)[
			: self.settings.top_k
		]


def mine(
	data: Graph | Dataset,
	top_k: int = 10,
	max_size: int | None = None,
	min_instances: int = 2,
	duplicates: str = "auto",
	automorphisms: str = "canonical",
	selection: str = TWO_STAGE,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	save_instances: str = "chosen",
	extension_graph: bool = False,
	output: str | os.PathLike | None = None,
	max_disk: int | None = None,
	combine: bool = False,
	importance: Importance | None = None,
	filter: Filter | None = None,
	watch: Watch | None = None,
) -> MiningResult:
	"""The ``top_k`` patterns with the smallest :math:`L(H) + L(D \\mid H)`.

	Every connected pattern of size up to ``max_size`` with at least ``min_instances``
	disjoint instances is scored on its own. A pattern's size is its number of edges,
	plus the labels beyond the first of each vertex and edge. Without a ``max_size``,
	the search goes on while the next size is sure to fit: in memory, at most
	:data:`MAX_INSTANCES` instances, and on the disk, within ``max_disk``. The result
	says how far it got. Ties go to the smaller pattern, then to the one with the
	smallest instance.

	``duplicates`` is how a pattern reached before is recognized (see
	:mod:`~itgm.mining.duplicates`), and ``automorphisms`` where the symmetries of a
	pattern come from (see :mod:`~itgm.mining.places`). Neither changes the result,
	except that the vertices of an instance of a symmetric pattern can be listed in
	another order that fits the pattern as well.

	``selection`` is how the disjoint instances behind a score are chosen: a
	:class:`~itgm.compression.select.Method`, or ``"two-stage"``, which scores every
	pattern with ``greedy`` and the best 10 of each size (or ``top_k``, if larger)
	again with ``auto``. Only ``"exact"`` guarantees the true best patterns; it
	raises :class:`~itgm.errors.CompressionError` if a choice takes too many steps.
	Choosing instances takes most of the time; ``greedy`` is the fastest.
	``mode``, ``graph_type``, ``config`` and ``theoretical`` say how lengths are
	measured, as in :func:`~itgm.compression.length.mdl_score`.

	``output`` is a new folder to search in. The disk then holds the instances of each
	size, the results are saved there (see :mod:`~itgm.mining.saved`), and
	:func:`resume` can go on with a run that was stopped. Its files take at most
	``max_disk`` bytes at a time: by default 10 GB, or less if half of the free space is
	less or if that would leave less than 5 GB free. Without ``output``, everything
	stays in memory, and :meth:`~itgm.mining.result.MiningResult.save` can save the
	result.

	What is saved are the best patterns, or with ``extension_graph=True``, every pattern
	searched and the steps between them. ``save_instances`` says which of their
	instances: ``"none"``, the ``"chosen"`` disjoint ones or ``"all"``. ``combine``
	joins the files with all instances, one for each size, into a single one.

	``importance``, ``filter`` and ``watch`` are your own functions (see
	:mod:`~itgm.mining.hooks`). ``importance(candidate)`` returns a number, and the best
	patterns are then those with the largest, whether or not they save bits; ties go to
	the smaller :math:`L(H) + L(D \\mid H)`. ``filter(candidate)`` returns ``"keep"``
	or ``True``; ``"hide"``, to extend a pattern but not report it; or ``"prune"`` or
	``False``, to drop it. It is called once for each pattern with enough instances,
	and the search finds every pattern that can be built one step at a time without a
	pruned one. ``watch(status)`` follows the search and can end it with
	``status.stop()``. With ``"two-stage"`` selection, a filter sees the ``greedy``
	score, and ``importance`` is asked again for the patterns that are scored again.
	``importance`` and ``filter`` should give the same answer each time for the same
	pattern. An exception in one of the functions ends the search.

	Raises :class:`~itgm.errors.MiningError` for bad arguments and if memory runs out,
	and :class:`~itgm.errors.DiskError` if the disk is too small for a given
	``max_size``.
	"""
	miner = Miner(
		data,
		top_k=top_k,
		min_instances=min_instances,
		duplicates=duplicates,
		automorphisms=automorphisms,
		selection=selection,
		mode=mode,
		graph_type=graph_type,
		config=config,
		theoretical=theoretical,
		save_instances=save_instances,
		extension_graph=extension_graph,
		output=output,
		max_disk=max_disk,
		combine=combine,
		max_size=max_size,
		importance=importance,
		filter=filter,
		watch=watch,
	)
	return _run(miner)


def resume(
	folder: str | os.PathLike,
	max_size: int | None = None,
	max_disk: int | None = None,
	importance: Importance | None = None,
	filter: Filter | None = None,
	watch: Watch | None = None,
) -> MiningResult:
	"""Go on with a search that was stopped, from the last size that it finished.

	``folder`` is the ``output`` of :func:`mine`. It holds the data graph and the
	settings, so nothing else is needed. A new ``max_size`` or ``max_disk`` replaces the
	one given before. The result is the same as if the search had never stopped.

	Functions cannot be saved. If the search had an ``importance`` function or a
	``filter``, give the same one again. ``watch`` can be a new one, or left out.
	"""
	hooks = Hooks(importance, filter, watch)
	run = open_stopped(Path(folder))
	if run is None:
		with Run(folder) as finished:
			return finished.result()
	with run:
		settings = run.settings
		given = {"importance": importance, "filter": filter}
		for name in FUNCTIONS:
			if getattr(settings, name) and given[name] is None:
				raise MiningError(
					f"the search has a function for {name}, which the folder cannot "
					f"hold; give it again, as resume(folder, {name}=...)"
				)
			if given[name] is not None and not getattr(settings, name):
				raise MiningError(
					f"the search was started without {name}, so it cannot be resumed "
					"with it"
				)
		if max_size is not None:
			check_int("max_size", max_size, 0)
			if max_size < len(run.sizes) - 1:
				raise MiningError(
					f"the run has already searched size {len(run.sizes) - 1}; "
					f"max_size must be at least that, got {max_size}"
				)
			settings = replace(settings, max_size=max_size)
		if max_disk is not None:
			settings = replace(settings, max_disk=max_disk)
		miner = Miner._resumed(run, settings, hooks)
	return _run(miner)


def _run(miner: Miner) -> MiningResult:
	"""Search as far as the settings say."""
	try:
		return _run_open(miner)
	finally:
		miner._store.close()


def _run_open(miner: Miner) -> MiningResult:
	max_size, on_disk = miner.settings.max_size, miner._folder is not None
	try:
		while not miner.finished and miner.size != max_size:
			if max_size is None and not miner.next_fits():
				size = miner.size + 1
				if on_disk:
					why = f"the instances of size {size} may not fit in max_disk"
				else:
					why = f"size {size} may have more than {MAX_INSTANCES:,} instances"
				return miner.finish(False, why)
			miner.step()
			if miner.stopped and not miner._exhausted and miner.size != max_size:
				return miner.finish(False)
	except MemoryError:
		size = miner.size
		why = f"out of memory while searching patterns of size {size + 1}"
		if on_disk:
			miner._store.stop(why, miner._progress())
			raise MiningError(f"{why}; the smaller sizes are saved") from None
		raise MiningError(f"{why}; use a max_size of at most {max(size, 0)}") from None
	except DiskError as exc:
		why = f"{exc} while searching size {miner.size + 1}"
		if max_size is None:
			return miner.finish(False, why)
		miner._store.stop(why, miner._progress())
		raise DiskError(
			f"{why}; the smaller sizes are saved, and the run can be resumed with a "
			"larger max_disk"
		) from None
	if miner._exhausted:
		why = "no larger pattern has enough instances"
		if miner.settings.filter:
			why += " and passes the filter"
		return miner.finish(True, why)
	return miner.finish(True, f"it reached max_size {max_size}")

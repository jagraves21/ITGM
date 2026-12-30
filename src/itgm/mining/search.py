"""The search itself: finding and scoring the patterns of one size after another.

:class:`Search` is the pure-Python backend's search, which
:class:`~itgm.mining.miner.Miner` runs. The C++ backend has one with the same attributes
and methods in ``itgm/_cpp/mining.py``, and both find the same patterns in the same
order. :mod:`~itgm.mining.ordered` has the searches that extend one pattern at a time.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from itgm.codes.permutations import Permutation
from itgm.compression import Method, Selection
from itgm.errors import MiningError
from itgm.graphs import Dataset
from itgm.graphs.graph import Graph
from itgm.mining.duplicates import CHECKS
from itgm.mining.extend import Extender, Extension, Parent
from itgm.mining.hooks import Candidate, Hooks, Verdict
from itgm.mining.initial import InitialPatterns
from itgm.mining.joined import Joined
from itgm.mining.places import canonical_generators, edge_generators
from itgm.mining.result import MinedPattern, Progress, SizeCount
from itgm.mining.scoring import scorer
from itgm.mining.settings import Settings
from itgm.mining.state import Known, rank
from itgm.mining.store import InstanceList, Level, Store

Report = Callable[[str, int, int, int, int, "MinedPattern | None"], bool]
"""Tells the ``watch`` function what happened, and says whether to stop: the event, the
size, how many patterns were found, how many were extended, how many there are to
extend, and the new pattern."""

BUSY = "the search is busy: a step has not returned yet"


@dataclass(frozen=True)
class Ranked:
	"""A pattern in the running for the top k."""

	pattern: MinedPattern
	smallest: tuple[int, ...]
	"""The key of its smallest instance."""

	@property
	def rank(self) -> tuple:
		"""Lower is better. Lengths and importances are rounded so that theoretical
		lengths, and what is worked out from them, can tie."""
		p = self.pattern
		return rank(p.mdl, p.size, p.importance, self.smallest)


@dataclass(frozen=True)
class Start:
	"""Where a search that was stopped goes on."""

	uncompressed: int | float
	sizes: tuple[SizeCount, ...]
	next_id: int
	best: list[Ranked]
	last: list[Known]
	"""The patterns of the last size that are to be extended, by ID."""
	patterns: list[MinedPattern]
	"""Every pattern, and the steps between them, for the extension graph."""
	links: list[tuple[int, int]]


class _Stopped(Exception):
	"""The ``watch`` function stopped the search inside a size."""


class _NewLevel:
	"""The size being built."""

	def __init__(self) -> None:
		self.known: list[Known] = []
		self.ranked: list[Ranked] = []
		self.links: set[tuple[int, int]] = set()
		self.extended = 0


class Built:
	"""The patterns of one size that were built so far."""

	def __init__(self, duplicates: str) -> None:
		self.check = CHECKS[duplicates]()
		self.ids: list[int | None] = []
		"""The ID of each pattern that the check knows, or ``None`` if it was
		dropped."""
		self.before: dict[tuple[int, ...], int | None] = {}
		"""The IDs, or ``None``, of the patterns that the check does not know, by the
		keys of their smallest instances: the initial patterns, and those that were
		found before the search was stopped and resumed."""


class Search:
	"""A breadth-first or beam search. The arguments are checked already. With
	``initial`` patterns, it starts from those. It works in the joined graph of the data
	(see :mod:`~itgm.mining.joined`).

	``uncompressed`` is L(D); ``sizes`` counts the patterns and instances of the
	finished sizes; ``best`` lists the best patterns so far, best first; and
	``patterns`` and ``links`` are those of the extension graph, if it is wanted."""

	def __init__(
		self,
		data: Joined | Dataset,
		settings: Settings,
		hooks: Hooks,
		store: Store,
		start: Start | None = None,
		initial: Sequence[Graph] = (),
	) -> None:
		self.settings = settings
		self._data, self._hooks, self._store = Joined.of(data), hooks, store
		self._extender = Extender(self._data.graph, from_vertices=bool(initial))
		self._initial = InitialPatterns(self._extender, initial)
		self._scorer = scorer(
			self._data,
			settings.mode,
			settings.graph_type,
			settings.config,
			settings.theoretical,
			settings.selection,
		)
		self._level: list[Known] = []
		self._ranked: list[Ranked] = []
		self.patterns: list[MinedPattern] = []
		self.links: list[tuple[int, int]] = []
		self.sizes: tuple[SizeCount, ...] = ()
		self._next = 0
		self._busy = False
		self._report: Report | None = None
		self._needs_links = settings.extension_graph
		if start is not None and start.sizes:
			# A theoretical length can differ in its last digit when worked out again.
			self._scorer.uncompressed = start.uncompressed
			self._level, self._ranked = start.last, start.best
			self.patterns, self.links = start.patterns, start.links
			self.sizes, self._next = start.sizes, start.next_id

	@property
	def uncompressed(self) -> int | float:
		return self._scorer.uncompressed

	@property
	def best(self) -> tuple[MinedPattern, ...]:
		return tuple(x.pattern for x in self._ranked)

	@property
	def exhausted(self) -> bool:
		"""Whether there is nothing left to extend."""
		first = self._initial.largest if self._initial else 1
		return len(self.sizes) > first and not self.sizes[-1].patterns

	def step(self, report: Report | None = None) -> None:
		"""Search the next size. If it is stopped inside the size or fails, nothing of
		that size is kept."""
		if self._busy:
			raise MiningError(BUSY)
		self._busy, self._report = True, report
		to_extend = len(self._level)
		try:
			if self._finish_step() and report is not None:
				size, found = len(self.sizes) - 1, self.sizes[-1].patterns
				report("size", size, found, to_extend, to_extend, None)
		finally:
			self._busy, self._report = False, None

	def _finish_step(self) -> bool:
		"""Search the next size. Returns whether it was finished, not stopped."""
		try:
			self._step()
		except _Stopped:
			self._store.abandon()
			return False
		except BaseException:
			self._store.abandon()
			raise
		return True

	def _report_within(
		self, new: _NewLevel, event: str, size: int, pattern: MinedPattern | None = None
	) -> None:
		"""Tell the ``watch`` function about a size that is not finished."""
		if self._report is not None and self._report(
			event, size, len(new.known), new.extended, len(self._level), pattern
		):
			raise _Stopped

	def _step(self) -> None:
		size, new = len(self.sizes), _NewLevel()
		built = Built(self.settings.duplicates)
		self._store.start(size)
		self._add_initial(new, size, built)
		if size == 0 and not self._initial:
			for graph, instances in self._extender.single_vertices():
				self._add(new, size, graph, instances, edge_generators(graph))
		self._extend(new, size, built)
		if size == 1 and not self._initial:
			for graph, instances in self._extender.single_edges():
				self._add(new, size, graph, instances, edge_generators(graph))
		best = self._rank(new)
		level = self._to_extend(new)
		patterns = [x.pattern for x in new.ranked]
		links = sorted(new.links)
		counts = SizeCount(len(patterns), sum(p.num_instances for p in patterns))
		sizes = (*self.sizes, counts)
		next_id = self._next + len(patterns)
		self._store.commit(
			Level(
				size=size,
				patterns=patterns,
				links=links,
				generators={
					x.number: x.generators for x in level if x.generators is not None
				},
				next_id=next_id,
				progress=Progress(
					self.uncompressed, sizes, tuple(x.pattern.id for x in best)
				),
				smallest={x.pattern.id: x.smallest for x in best},
				beam=None
				if self.settings.beam_width is None
				else [x.number for x in level],
			)
		)
		if len(level) < len(new.known):
			extended = {x.number for x in level}
			for x in new.known:
				if x.number not in extended:
					self._store.drop(x.number)
		if self.settings.extension_graph:
			self.patterns += patterns
			self.links += links
		self.sizes, self._next = sizes, next_id
		self._level, self._ranked = level, best
		self._initial.forget(size)

	def _add_initial(self, new: _NewLevel, size: int, built: Built) -> None:
		"""Add the initial patterns of a size to ``new`` before any others, unless
		``built`` has them already."""
		for graph, instances in self._initial.of_size(size):
			key = self._extender.key(graph, *instances.row(0))
			if key not in built.before:
				built.before[key] = self._add(new, size, graph, instances, None)

	def _to_extend(self, new: _NewLevel) -> list[Known]:
		"""The patterns of a new size that the next one is built from: all of them, or
		in a beam search, the best ones, by ID. Hidden patterns are ranked too."""
		width = self.settings.beam_width
		if width is None or len(new.known) <= width:
			return new.known
		# Both lists of a new size have the same patterns in the same order.
		order = sorted(range(len(new.ranked)), key=lambda i: new.ranked[i].rank)
		return [new.known[i] for i in sorted(order[:width])]

	def next_counts(self) -> list[tuple[int, int, int]]:
		"""The most instances of the next size that come from each pattern of the last
		one, after the pattern's numbers of vertices and edges. Those are 0 for the
		single edges and vertices, which come from no pattern. An initial pattern of
		the next size counts with its own numbers and all its instances."""
		if self._busy:
			raise MiningError(BUSY)
		size, out = len(self.sizes), []
		if self._initial:
			out += self._count_initial(size)
		elif size == 0:
			out.append((0, 0, sum(map(len, self._extender.vertex_labels))))
		elif size == 1:
			out.append((0, 0, self._extender.count_edges()))
		for known in self._level:
			graph = known.graph
			instances = self._store.load(known.number, graph)
			count = self._extender.count(graph, instances)
			out.append((graph.num_vertices, len(graph.edges), count))
		return out

	def _count_initial(self, size: int) -> list[tuple[int, int, int]]:
		"""The instances of each initial pattern of a size, in the same form."""
		return [
			(graph.num_vertices, len(graph.edges), len(instances))
			for graph, instances in self._initial.of_size(size)
		]

	def _extend(self, new: _NewLevel, size: int, built: Built) -> None:
		"""Add every extension of the patterns of the last size to ``new``."""
		for known in self._level:
			self._extend_one(new, size, known, built)
			self._store.drop(known.number)
			new.extended += 1
			self._report_within(new, "extended", size)

	def _extend_one(
		self, new: _NewLevel, size: int, known: Known, built: Built
	) -> None:
		"""Add every extension of one pattern to ``new``. ``built`` has the patterns of
		their size that were built before."""
		check, ids = built.check, built.ids
		lookup = self.settings.automorphisms == "lookup"
		links = self._needs_links
		instances = self._store.load(known.number, known.graph)
		if known.generators is None:
			known.generators = canonical_generators(known.graph)
		parent = Parent(self._extender, known.graph, instances, known.generators)
		check.start(parent)
		for extension in self._extensions(parent):
			i = check.find(extension)
			if i is None:
				found = extension.collect()
				i = check.add(extension, found)
				if i == len(ids) and built.before:
					key = self._extender.key(extension.graph, *found.row(0))
					if key in built.before:
						ids.append(built.before[key])
				if i == len(ids):
					number = self._add(new, size, extension.graph, found, None)
					ids.append(number)
					if lookup and number is not None:
						generators = extension.lookup_generators(found)
						new.known[-1].generators = generators
			if links and ids[i] is not None:
				new.links.add((known.number, ids[i]))

	def _extensions(self, parent: Parent) -> Iterable[Extension]:
		"""The extensions of a pattern that are worth building."""
		return self._extender.extensions(parent)

	def _add(
		self,
		new: _NewLevel,
		size: int,
		graph: Graph,
		instances: InstanceList,
		generators: list[Permutation] | None,
	) -> int | None:
		"""Score and keep a new pattern. Returns its ID, or ``None`` if it has too few
		instances or graphs, or the filter prunes it."""
		if self._data.num_graphs(instances) < self.settings.min_graphs:
			return None
		if not self._scorer.has_disjoint(graph, instances, self.settings.min_instances):
			return None
		candidate = Candidate(self._scorer, self._data, graph, size, instances)
		verdict = self._hooks.verdict(candidate)
		if verdict is Verdict.PRUNE:
			return None
		number = self._next + len(new.known)
		self._store.save(number, graph, instances)
		new.known.append(Known(number, graph, generators))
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
			num_graphs=candidate.num_graphs,
			joined=self._data,
		)
		smallest = self._extender.key(graph, *instances.row(0))
		new.ranked.append(Ranked(pattern, smallest))
		self._report_within(new, "pattern", size, pattern)
		return number

	def _rank(self, new: _NewLevel) -> list[Ranked]:
		"""The top k with the patterns of a new size, whose instances are still in the
		store. The best of them are scored again if the selection has two stages."""
		if self._scorer.two_stage:
			shown = [i for i, x in enumerate(new.ranked) if not x.pattern.hidden]
			order = sorted(shown, key=lambda i: new.ranked[i].rank)
			for i in order[: max(self.settings.rescore, self.settings.top_k)]:
				new.ranked[i] = self._again(new.ranked[i])
		return self._top([*self._ranked, *filter(self._worthy, new.ranked)])

	def _again(self, x: Ranked) -> Ranked:
		"""A pattern scored in the second stage. Its instances must be in the store."""
		p = x.pattern
		instances = self._store.load(p.id, p.graph)
		s: Selection = self._scorer.select(p.graph, instances, Method.AUTO)
		candidate = Candidate(self._scorer, self._data, p.graph, p.size, instances, s)
		pattern = replace(
			p,
			data_length=s.length,
			instances=s.instances,
			optimal=s.optimal,
			importance=self._hooks.importance(candidate),
		)
		return Ranked(pattern, x.smallest)

	def _worthy(self, x: Ranked) -> bool:
		"""Whether a pattern may be among the best."""
		p = x.pattern
		return not p.hidden and (self.settings.importance or p.bits_saved > 0)

	def _top(self, running: Iterable[Ranked]) -> list[Ranked]:
		return sorted(running, key=lambda x: x.rank)[: self.settings.top_k]

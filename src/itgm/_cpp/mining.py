"""The search of :mod:`itgm.mining` in C++.

:class:`Search` has the attributes and methods of the pure-Python
:class:`itgm.mining.search.Search`, and finds the same patterns in the same order. The
user's functions still run in Python: C++ calls them through :class:`_Calls`. In memory,
the instance lists stay in C++; with a results folder, C++ hands them to the
:class:`~itgm.mining.disk.DiskStore` or :class:`~itgm.mining.spilling.SpillingStore`.
"""

from __future__ import annotations

from array import array
from collections.abc import Sequence

from itgm import _core
from itgm._cpp import _MAX_INT, _config, _from_data, _graph, _type
from itgm.compression import Instance, Method, Selection
from itgm.errors import MiningError
from itgm.graphs import Dataset
from itgm.graphs.graph import Graph
from itgm.mining.hooks import Candidate, Hooks
from itgm.mining.joined import Joined
from itgm.mining.result import MinedPattern, Progress, SizeCount
from itgm.mining.search import BUSY, Ranked, Report, Start
from itgm.mining.settings import Settings
from itgm.mining.state import Found, Known, SearchState, Walks
from itgm.mining.store import InstanceList, Level, Store


def _from_core(graph: _core.Graph) -> Graph:
	"""The Python copy of a C++ graph, which keeps the C++ one."""
	return _from_data(graph.data(), graph)


def _instance_list(shape: tuple[int, int, bytes]) -> InstanceList:
	num_vertices, num_edges, data = shape
	return InstanceList.of(num_vertices, num_edges, array("i", data))


def _pattern_data(p: MinedPattern) -> tuple:
	"""A pattern as C++ takes it; see ``pattern_data`` in ``bindings/mining.cpp``."""
	return (
		p.id,
		_graph(p.graph),
		p.size,
		p.pattern_length,
		p.data_length,
		p.uncompressed,
		p.num_instances,
		p.optimal,
		[(x.vertices, x.edges) for x in p.instances],
		p.importance,
		p.hidden,
		p.num_graphs,
	)


class MemoryStore(Store):
	"""Keeps instance lists in the memory of C++, for :class:`Search`. The methods that
	only the search calls are in C++."""

	def __init__(self, keep: str = "none") -> None:
		self.core = _core.MemoryStore(keep)

	def __len__(self) -> int:
		"""How many lists there are."""
		return len(self.core)

	def load(self, number: int, pattern: Graph | None = None) -> InstanceList:
		return _instance_list(self.core.get(number))

	def start(self, size: int) -> None:
		raise NotImplementedError

	def save(self, number: int, pattern: Graph, instances: InstanceList) -> None:
		raise NotImplementedError


def _small(value: int | None) -> int | None:
	return None if value is None else min(value, _MAX_INT)


class _Score:
	"""Works out the score of one candidate, in place of a
	:class:`~itgm.mining.scoring.Scorer`."""

	def __init__(self, candidate: _core.Candidate, uncompressed: int | float) -> None:
		self._candidate, self.uncompressed = candidate, uncompressed

	def select(self, graph: Graph, instances: InstanceList) -> Selection:
		chosen, length, method, optimal = self._candidate.selection()
		return Selection(
			tuple(Instance._of(*x) for x in chosen), length, Method(method), optimal
		)

	def pattern_length(self, graph: Graph) -> int | float:
		return self._candidate.pattern_length()


class _Calls:
	"""What C++ calls during a step: the user's functions, and the store."""

	def __init__(self, search: Search, report: Report | None) -> None:
		self._search, self._report = search, report
		self._last: tuple | None = None
		self._candidate: tuple | None = None
		self._new: dict[int, Graph] = {}
		"""The graphs of the size being built, by ID, for the store."""

	def _graph(self, core: _core.Graph) -> Graph:
		"""The Python copy of ``core``. The last one is kept, because C++ often passes
		the same graph several times in a row."""
		if self._last is None or self._last[0] is not core:
			self._last = core, _from_core(core)
		return self._last[1]

	def _pattern(self, data: tuple) -> MinedPattern:
		return self._search.mined(data, self._graph(data[1]))

	def _of(self, core: _core.Candidate) -> Candidate:
		"""The same object for the filter and for the importance function."""
		if self._candidate is None or not self._candidate[0].same_as(core):
			search = self._search
			self._candidate = (
				core,
				Candidate(
					_Score(core, search.uncompressed),
					search.joined,
					self._graph(core.graph()),
					core.size(),
					_instance_list(core.all_instances()),
				),
			)
		return self._candidate[1]

	# -- the user's functions -----------------------------------------------------

	def importance(self, candidate: _core.Candidate) -> float:
		return self._search.hooks.importance(self._of(candidate))

	def filter(self, candidate: _core.Candidate) -> str:
		return self._search.hooks.verdict(self._of(candidate)).value

	def watch(
		self,
		event: str,
		size: int,
		found: int,
		extended: int,
		to_extend: int,
		pattern: tuple | None,
	) -> bool:
		if event == "size":
			self._search._update()
		new = None if pattern is None else self._pattern(pattern)
		return self._report(event, size, found, extended, to_extend, new)

	# -- the store ----------------------------------------------------------------

	def start(self, size: int) -> None:
		self._search.store.start(size)

	def save(self, number: int, graph: _core.Graph, instances: tuple) -> None:
		self._new[number] = self._graph(graph)
		self._search.store.save(number, self._new[number], _instance_list(instances))

	def load(self, number: int, core: _core.Graph) -> array:
		search = self._search
		graph = self._new.get(number) or search.graphs.get(number) or self._graph(core)
		return search.store.load(number, graph).numbers

	def drop(self, number: int) -> None:
		self._search.store.drop(number)

	def discard(self, number: int) -> None:
		self._search.store.discard(number)

	def abandon(self) -> None:
		self._search.store.abandon()

	def commit(
		self,
		size: int,
		patterns: list[tuple],
		links: list[tuple[int, int]],
		generators: list[tuple[int, list[tuple[int, ...]]]],
		next_id: int,
		sizes: list[tuple[int, int]],
		top: list[tuple[int, tuple[int, ...]]],
		beam: list[int] | None,
	) -> None:
		search = self._search
		mined = [search.mined(data, self._new[data[0]]) for data in patterns]
		search.store.commit(
			Level(
				size=size,
				patterns=mined,
				links=links,
				generators=dict(generators),
				next_id=next_id,
				progress=Progress(
					search.uncompressed,
					tuple(SizeCount(*x) for x in sizes),
					tuple(number for number, _ in top),
				),
				smallest=dict(top),
				beam=beam,
			)
		)
		search.graphs, search.committed = self._new, mined


def _state_data(state: SearchState) -> tuple:
	"""A state as C++ takes it; see ``StateData`` in ``bindings/mining.cpp``."""
	walks = state.walks
	return (
		state.uncompressed,
		list(state.sizes),
		list(state.found),
		[(x.number, _graph(x.graph), x.generators) for x in state.waiting],
		[
			[(_pattern_data(x), y and _pattern_data(y)) for x, y in shortlist]
			for shortlist in state.best
		],
		state.extended,
		state.skipped,
		walks and (walks.random, walks.at, walks.next, walks.start, walks.children),
		[_pattern_data(p) for p in state.patterns],
		state.links,
		state.starting,
	)


class Search:
	"""See :class:`itgm.mining.search.Search`."""

	def __init__(
		self,
		data: Joined | Dataset,
		settings: Settings,
		hooks: Hooks,
		store: Store,
		start: Start | SearchState | None = None,
		initial: Sequence[Graph] = (),
	) -> None:
		self.joined, self.settings = Joined.of(data), settings
		self.hooks, self.store = hooks, store
		if start is not None and not start.sizes:
			start = None
		how = (
			min(settings.top_k, _MAX_INT),
			min(settings.min_instances, _MAX_INT),
			settings.duplicates,
			settings.automorphisms,
			settings.selection,
			settings.mode.value,
			_type(settings.graph_type),
			_config(settings.config),
			settings.theoretical,
			settings.extension_graph,
			settings.importance,
			settings.filter,
			settings.search,
			_small(settings.beam_width),
			_small(settings.max_size),
			_small(settings.max_patterns),
			settings.save_instances,
			settings.draws,
			settings.seed,
			min(settings.min_graphs, _MAX_INT),
			_small(settings.rescore),
		)
		checkpoint = state = None
		if isinstance(start, SearchState):
			state = _state_data(start)
		elif start is not None:
			checkpoint = (
				start.uncompressed,
				list(start.sizes),
				start.next_id,
				[(_pattern_data(x.pattern), x.smallest) for x in start.best],
				[(x.number, _graph(x.graph), x.generators) for x in start.last],
			)
		memory = store.core if isinstance(store, MemoryStore) else None
		self._core = _core.Miner(
			[_graph(g) for g in self.joined.dataset],
			how,
			memory,
			checkpoint,
			state,
			store.saves_state,
			[_graph(pattern) for pattern in initial],
		)
		self._stepping = False
		self.uncompressed = self._core.uncompressed()
		self._begin(start)

	def _begin(self, start: Start | None) -> None:
		"""Set what is known before the first step."""
		self.graphs = {} if start is None else {x.number: x.graph for x in start.last}
		"""The graphs of the last size, by ID, for a store in Python."""
		self.committed: list[MinedPattern] | None = None
		self.patterns: list[MinedPattern] = [] if start is None else start.patterns
		self.links: list[tuple[int, int]] = [] if start is None else start.links
		self.sizes: tuple[SizeCount, ...] = () if start is None else start.sizes
		best: list[Ranked] = [] if start is None else start.best
		self.best: tuple[MinedPattern, ...] = tuple(x.pattern for x in best)

	def mined(self, data: tuple, graph: Graph | None = None) -> MinedPattern:
		"""The Python copy of a pattern that C++ found."""
		number, core, *lengths, chosen, importance, hidden, num_graphs = data
		return MinedPattern(
			number,
			graph or _from_core(core),
			*lengths,
			tuple(Instance._of(*x) for x in chosen),
			importance,
			hidden,
			num_graphs,
			self.joined,
		)

	@property
	def exhausted(self) -> bool:
		return self._core.exhausted()

	def step(self, report: Report | None = None) -> None:
		if self._stepping:
			raise MiningError(BUSY)
		self._stepping = True
		try:
			self._core.step(_Calls(self, report), report is not None)
			self._update()
		finally:
			self._stepping, self.committed = False, None

	def _update(self) -> None:
		"""Copy what C++ found in the last size, if that is not done yet."""
		core = self._core
		sizes = core.sizes()
		if len(sizes) == len(self.sizes):
			return
		new = self.committed
		if self.settings.extension_graph:
			first = sum(x.patterns for x in self.sizes)
			if new is None:
				new = list(map(self.mined, core.patterns(first)))
			self.patterns += new
			self.links += core.links(first)
		known = {p.id: p for p in (*self.best, *(new or ()))}
		self.best = tuple(
			known.get(number) or self.mined(data)
			for number, data in core.best(list(known))
		)
		self.sizes = tuple(SizeCount(*x) for x in sizes)

	def next_counts(self) -> list[tuple[int, int, int]]:
		return self._core.next_counts(_Calls(self, None))


class OrderedSearch(Search):
	"""See :class:`itgm.mining.ordered.OrderedSearch`. Everything stays in C++ until it
	is asked for."""

	def _begin(self, start: SearchState | None) -> None:
		self.graphs = {}
		self.skipped = 0 if start is None else start.skipped

	def _update(self) -> None:
		pass

	@property
	def sizes(self) -> tuple[SizeCount, ...]:
		return tuple(SizeCount(*x) for x in self._core.sizes())

	@property
	def best(self) -> tuple[MinedPattern, ...]:
		return tuple(map(self.mined, self._core.ordered_best()))

	@property
	def patterns(self) -> list[MinedPattern]:
		patterns, _ = self._core.extension_graph()
		return list(map(self.mined, patterns))

	@property
	def links(self) -> list[tuple[int, int]]:
		_, links = self._core.extension_graph()
		return links

	def skip(self) -> None:
		self._core.skip(_Calls(self, None))
		self.skipped += 1

	@property
	def state(self) -> SearchState:
		found, waiting, best, extended, walks, starting = self._core.state()

		def mined(data: tuple | None) -> MinedPattern | None:
			return data and self.mined(data)

		return SearchState(
			uncompressed=self.uncompressed,
			sizes=self.sizes,
			found=[Found(*x) for x in found],
			waiting=[Known(number, _from_core(x), a) for number, x, a in waiting],
			best=[[(mined(x), mined(y)) for x, y in shortlist] for shortlist in best],
			extended=extended,
			skipped=self.skipped,
			walks=walks and Walks(*walks),
			patterns=self.patterns,
			links=self.links,
			starting=starting,
		)

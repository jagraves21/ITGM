"""Scoring patterns, and the minimum number of disjoint instances.

A pattern's score is :math:`L(H) + L(D \\mid H)`, with the disjoint instances that
:func:`~itgm.compression.select.select_instances` chooses. In a collection of graphs, it
is the score that :mod:`~itgm.compression.collection` defines.
"""

from __future__ import annotations

from collections.abc import Sequence

from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.compression import (
	Instance,
	Method,
	Mode,
	Objective,
	Selection,
	select_instances,
)
from itgm.compression.collection import (
	_choose_graphs,
	_header_length,
	_list_lengths,
	used_type,
)
from itgm.compression.header import content_type
from itgm.compression.length import compressed_length
from itgm.compression.scheme import Scheme
from itgm.errors import MiningError
from itgm.graphs import Dataset
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.mining.joined import Joined
from itgm.mining.store import InstanceList

TWO_STAGE = "two-stage"
SELECTIONS = (TWO_STAGE, *(method.value for method in Method))
"""How to choose the instances that score a pattern. ``"two-stage"`` uses
``greedy`` for every pattern and then ``auto`` for the best of each size; the
others use one :class:`~itgm.compression.select.Method` for all."""

RESCORED = 10
"""How many patterns of each size ``"two-stage"`` scores again, unless the search
returns more patterns than this."""

MINIMUM_LIMIT = 200_000
"""The steps the exact search for a minimum of 3 or more disjoint instances may
take before the pattern is kept without an answer."""


class Scorer:
	"""Scores the patterns of one data graph, all in the same way."""

	def __init__(
		self,
		data: Graph,
		mode: Mode | str = Mode.LOSSLESS,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
		selection: str = TWO_STAGE,
	) -> None:
		if selection not in SELECTIONS:
			raise MiningError(
				f"unknown selection {selection!r}; expected one of {SELECTIONS}"
			)
		self.data = data
		self.mode = Mode.of(mode)
		self.graph_type = data.minimal_type() if graph_type is None else graph_type
		self.config = config or CodeConfig()
		self.theoretical = theoretical
		self.two_stage = selection == TWO_STAGE
		self.method = Method.GREEDY if self.two_stage else Method(selection)
		self._code = GraphCode(self.graph_type, data.alphabets, self.config)
		self.uncompressed = self._code.length(data, theoretical)
		"""L(D)"""

	def pattern_length(self, pattern: Graph) -> int | float:
		"""L(H)"""
		return self._code.length(pattern, self.theoretical)

	def select(
		self, pattern: Graph, instances: InstanceList, method: Method | None = None
	) -> Selection:
		"""The instances to compress by, and L(D | H). ``method`` defaults to the one
		that every pattern is scored with."""
		return select_instances(
			self.data,
			pattern,
			instances,
			self.mode,
			self.graph_type,
			self.config,
			self.theoretical,
			check=False,
			method=method or self.method,
		)

	def has_disjoint(
		self,
		pattern: Graph,
		instances: InstanceList,
		minimum: int,
		limit: int = MINIMUM_LIMIT,
	) -> bool:
		"""Whether ``minimum`` of the instances share no vertices.

		The answer is exact for a minimum of 1 or 2. For more, it is ``True`` when the
		search takes more than ``limit`` steps without settling it.
		"""
		if len(instances) < minimum:
			return False
		if minimum == 1 or not pattern.edges:
			return True
		return self._has_disjoint(pattern, instances, minimum, limit)

	def _has_disjoint(
		self, pattern: Graph, instances: InstanceList, minimum: int, limit: int
	) -> bool:
		sets = list({frozenset(vertices) for vertices, _ in instances.rows()})
		if minimum == 2:
			return _two_disjoint(sets)
		if _many_disjoint(sets, minimum):
			return True
		found = self._largest(self.data, pattern, instances, limit)
		return len(found.instances) >= minimum or not found.optimal

	def _largest(
		self, data: Graph, pattern: Graph, instances: Sequence[Instance], limit: int
	) -> Selection:
		"""The most disjoint instances in a graph."""
		return select_instances(
			data,
			pattern,
			instances,
			Mode.NON_COLLAPSING,  # the count does not depend on the mode
			self.graph_type,
			self.config,
			check=False,
			method=Method.AUTO,
			objective=Objective.SIZE,
			limit=limit,
		)


class CollectionScorer(Scorer):
	"""Scores the patterns of a collection, whose instances have the numbers of the
	joined graph.

	The scores are those of :func:`~itgm.compression.collection.select_in_collection`,
	but most of the work is only for the graphs that contain a pattern. The length of
	every graph with the ordinary code is worked out once. So is the length of every
	graph as a compressed one without instances: it only depends on the graph and on the
	alphabets of the compressed graph, which few patterns change.
	"""

	def __init__(
		self,
		data: Joined | Dataset,
		mode: Mode | str = Mode.LOSSLESS,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
		selection: str = TWO_STAGE,
	) -> None:
		self._joined = Joined.of(data)
		self._graphs = self._joined.dataset
		if graph_type is None:
			graph_type = self._graphs.minimal_type()
		super().__init__(
			self._joined.graph, mode, graph_type, config, theoretical, selection
		)
		self._header: int | float = 0
		self._used = self.graph_type
		if self.mode.lossless:
			self._used = used_type(self._graphs, self.graph_type)
			self._header = _header_length(self.graph_type, theoretical)
		code = GraphCode(self._used, self._graphs.alphabets, self.config)
		self._plain = [code.length(g, theoretical) for g in self._graphs]
		self._sum = sum(self._plain)
		self.uncompressed = self._sum + self._header
		contents: dict[GraphType, int] = {}
		self._content = [
			contents.setdefault(content_type(g, self._used), len(contents))
			for g in self._graphs
		]
		"""Which of the content types each graph has."""
		self._contents = tuple(contents)
		self._saved_empty: dict[tuple, list[int | float]] = {}
		self._lists = _list_lengths(len(self._graphs), theoretical)

	def _empty(self, pattern: Graph) -> list[int | float]:
		"""The bits saved in each graph by compressing it without an instance, which are
		usually negative, and after them the largest."""
		alphabets = self._graphs.alphabets
		key = tuple(
			Scheme.of(
				pattern, self._used, alphabets, self.mode, content
			).compressed_alphabets
			for content in self._contents
		)
		if key not in self._saved_empty:
			saved = [
				plain
				- compressed_length(
					g,
					pattern,
					(),
					self.mode,
					self._used,
					self.config,
					self.theoretical,
					check=False,
				)
				for g, plain in zip(self._graphs, self._plain, strict=True)
			]
			self._saved_empty[key] = [*saved, max(saved)]
		return self._saved_empty[key]

	def _needs_empty(self, support: int, most: int | float) -> bool:
		"""Whether listing graphs without an instance could pay off when ``support``
		graphs have one, and ``most`` is the most that it saves in one graph.

		The list is longest when half of the graphs are on it, and as long for ``m``
		graphs as for all but ``m``. So with few graphs on it, it only gets shorter by
		listing most of the others, which costs bits for each."""
		n = len(self._graphs)
		if 2 * support >= n or most >= 0:
			return True
		others = n - 2 * support + 1
		return others * -most <= self._lists[support] - self._lists[0] + 1e-3

	def select(
		self, pattern: Graph, instances: InstanceList, method: Method | None = None
	) -> Selection:
		method = method or self.method
		chosen, saved, methods = {}, {}, set()
		for i, found in self._joined.lists(instances).items():
			s = select_instances(
				self._graphs[i],
				pattern,
				found,
				self.mode,
				self._used,
				self.config,
				self.theoretical,
				check=False,
				method=method,
			)
			chosen[i], saved[i] = s.instances, self._plain[i] - s.length
			methods.add(s.method)
		candidates = [(i, saved[i], len(x)) for i, x in chosen.items()]
		empty = self._empty(pattern)
		if self._needs_empty(len(chosen), empty[-1]):
			for i in range(len(self._graphs)):
				if i not in chosen:
					saved[i] = empty[i]
					candidates.append((i, saved[i], 0))
		listed = _choose_graphs(
			len(self._graphs), self._sum, candidates, self.theoretical
		)
		length = self._header + self._lists[len(listed)] + self._sum
		length -= sum(saved[i] for i in listed)
		used = max(methods, key=_WEAKEST.index, default=Method.EXACT)
		return Selection(
			tuple(x for i in listed for x in self._joined.join(i, chosen.get(i, ()))),
			length,
			used,
			used is Method.EXACT,
		)

	def _has_disjoint(
		self, pattern: Graph, instances: InstanceList, minimum: int, limit: int
	) -> bool:
		if self._joined.num_graphs(instances) >= minimum:
			return True
		sets = list({frozenset(vertices) for vertices, _ in instances.rows()})
		if minimum == 2:  # all of them are in one graph
			return _two_disjoint(sets)
		if _many_disjoint(sets, minimum):
			return True
		most = 0
		for i, found in self._joined.lists(instances).items():
			s = self._largest(self._graphs[i], pattern, found, limit)
			most += len(s.instances)
			if most >= minimum or not s.optimal:
				return True
		return False


_WEAKEST = (Method.EXACT, Method.SWAPS, Method.GREEDY)


def scorer(
	data: Joined,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	selection: str = TWO_STAGE,
) -> Scorer:
	"""What scores the patterns of a graph or a collection."""
	arguments = (mode, graph_type, config, theoretical, selection)
	if len(data) == 1:
		return Scorer(data.graph, *arguments)
	return CollectionScorer(data, *arguments)


def _many_disjoint(sets: Sequence[frozenset[int]], minimum: int) -> bool:
	"""Whether taking every set that is disjoint from those taken gives enough."""
	used: set[int] = set()
	taken = 0
	for x in sets:
		if used.isdisjoint(x):
			used |= x
			taken += 1
			if taken == minimum:
				return True
	return False


def _two_disjoint(sets: Sequence[frozenset[int]]) -> bool:
	"""Whether two of the sets are disjoint."""
	total = len(sets)
	at: dict[int, list[int]] = {}
	for i, x in enumerate(sets):
		for v in x:
			at.setdefault(v, []).append(i)
	if any(len(members) == total for members in at.values()):
		return False  # all of them share a vertex
	# The sets that meet x number at most the sum over its vertices, so usually
	# the first x tried has a partner. Bit sets settle the rest.
	order = sorted(range(total), key=lambda i: sum(len(at[v]) for v in sets[i]))
	if sum(len(at[v]) for v in sets[order[0]]) < total:
		return True
	masks = {}
	for v, members in at.items():
		bits = bytearray(total // 8 + 1)
		for i in members:
			bits[i >> 3] |= 1 << (i & 7)
		masks[v] = int.from_bytes(bits, "little")
	everything = (1 << total) - 1
	for i in order:
		met = 0
		for v in sets[i]:
			met |= masks[v]
		if met != everything:
			return True
	return False

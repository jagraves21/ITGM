"""L(D | H) and the MDL score, from counts alone.

A graph's codeword length depends only on its :class:`~itgm.codes.GraphStats`.
Compression changes only the vertices of the instances and the edges at them,
so the compressed graph's counts are the data graph's counts (computed once per
graph and cached on it) with those elements taken out and their rewritten
versions put in. Neither the compressed graph nor a canonical form is ever
built: one call costs time in proportion to the instances' sizes and degrees.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from itgm.codes.components import GraphStats
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.compression.compress import _U, _prepare, _result_type, _rewrite
from itgm.compression.instances import Instance
from itgm.compression.scheme import Mode, Scheme
from itgm.graphs.edges import UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType, Labeling
from itgm.graphs.labels import Part

_CACHE = "_itgm_graph_stats"


def _stats(g: Graph) -> GraphStats:
	"""``GraphStats.of(g)``, cached on the (immutable) graph."""
	cached = g.__dict__.get(_CACHE)
	if cached is None:
		cached = GraphStats.of(g)
		g.__dict__[_CACHE] = cached
	return cached


class _Counts:
	"""Mutable counts, to be turned into a :class:`GraphStats`."""

	def __init__(self, stats: GraphStats) -> None:
		self.n = stats.num_vertices
		self.nu = stats.num_undirected
		self.nd = stats.num_directed
		self.plus = stats.ones_plus
		self.minus = stats.ones_minus
		self.sizes = {p: Counter(dict(stats.label_sizes[p])) for p in Part}

	def edge(self, e, size: int, sign: int) -> None:
		if isinstance(e, (UndirectedEdge, _U)):
			self.nu += sign
			self.plus += sign * len(e.vertices)
		else:
			self.nd += sign
			self.plus += sign * len(e.head)
			self.minus += sign * len(e.tail)
		self.sizes[e.part][size] += sign

	def stats(self) -> GraphStats:
		return GraphStats(
			num_vertices=self.n,
			num_undirected=self.nu,
			num_directed=self.nd,
			ones_plus=self.plus,
			ones_minus=self.minus,
			label_sizes={
				p: tuple(sorted((s, c) for s, c in self.sizes[p].items() if c))
				for p in Part
			},
		)


def _viewed(counter: Counter, viewed: bool) -> Counter:
	"""A part's label-size counts once unlabeled elements get label 0."""
	if not viewed:
		return counter
	return Counter({1: sum(counter.values())}) if counter else Counter()


def _compressed_stats(
	data: Graph, instances: tuple[Instance, ...], scheme: Scheme
) -> tuple[GraphStats, GraphType]:
	rw = _rewrite(data, instances, scheme)
	t = scheme.data_type
	counts = _Counts(_stats(data))
	vview = t.vertex_labeling is Labeling.NONE
	counts.sizes[Part.VERTEX] = _viewed(counts.sizes[Part.VERTEX], vview)
	eview = {
		p: p in scheme.edge_base and t.labeling(p) is Labeling.NONE
		for p in (Part.UNDIRECTED, Part.DIRECTED)
	}
	for p, viewed in eview.items():
		counts.sizes[p] = _viewed(counts.sizes[p], viewed)

	k = len(instances)
	for instance in instances:
		for v in instance.vertices:
			size = 1 if vview else len(data.vertex_labels[v])
			counts.sizes[Part.VERTEX][size] -= 1
	counts.n += k - k * scheme.pattern.num_vertices + rw.num_bridges
	counts.sizes[Part.VERTEX][1] += k + rw.num_bridges

	for e in rw.touched:
		edge = data.edges[e]
		counts.edge(edge, 1 if eview[edge.part] else len(edge.labels), -1)
	for edge in rw.edges:
		counts.edge(edge, len(edge.labels), +1)
	return counts.stats(), _result_type(scheme, rw)


def compressed_stats(
	data: Graph,
	pattern: Graph,
	instances: Sequence[Instance],
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	check: bool = True,
) -> tuple[GraphStats, GraphType]:
	"""The counts and code type of the compressed graph, without building it.

	Equal to ``GraphStats.of(c.graph)`` and ``c.graph_type`` for
	``c = compress(data, pattern, instances, mode, graph_type)``.
	"""
	scheme, instances = _prepare(data, pattern, instances, mode, graph_type, check)
	return _compressed_stats(data, instances, scheme)


def compressed_length(
	data: Graph,
	pattern: Graph,
	instances: Sequence[Instance],
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	check: bool = True,
) -> int | float:
	"""L(D | H): the codeword length of the compressed graph.

	The compressed graph is sent with the code of its type and alphabets (see
	:class:`~itgm.compression.scheme.Scheme`), which the receiver knows from the
	data's type, the data's alphabets and the pattern.
	"""
	scheme, instances = _prepare(data, pattern, instances, mode, graph_type, check)
	stats, t = _compressed_stats(data, instances, scheme)
	code = GraphCode(t, scheme.compressed_alphabets, config or CodeConfig())
	return code.length_of(stats, theoretical)


@dataclass(frozen=True)
class Score:
	"""The MDL score of a pattern: ``total = pattern + data``.

	``pattern`` is L(H), the pattern's codeword length with the data's code;
	``data`` is L(D | H); ``uncompressed`` is L(D), for comparison.
	"""

	pattern: int | float
	data: int | float
	uncompressed: int | float

	@property
	def total(self) -> int | float:
		return self.pattern + self.data

	@property
	def ratio(self) -> float:
		"""``total / uncompressed``: below 1 when the pattern compresses the data."""
		return self.total / self.uncompressed


def mdl_score(
	data: Graph,
	pattern: Graph,
	instances: Sequence[Instance],
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	check: bool = True,
) -> Score:
	"""L(H) + L(D | H), with L(D) for comparison.

	The pattern and the data are both sent with the code of the data's type and
	alphabets.
	"""
	scheme, instances = _prepare(data, pattern, instances, mode, graph_type, check)
	config = config or CodeConfig()
	stats, t = _compressed_stats(data, instances, scheme)
	data_code = GraphCode(scheme.data_type, data.alphabets, config)
	compressed_code = GraphCode(t, scheme.compressed_alphabets, config)
	return Score(
		pattern=data_code.length_of(_stats(pattern), theoretical),
		data=compressed_code.length_of(stats, theoretical),
		uncompressed=data_code.length_of(_stats(data), theoretical),
	)

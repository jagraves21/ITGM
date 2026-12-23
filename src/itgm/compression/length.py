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

from itgm import _backend
from itgm.codes.components import GraphStats
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.compression.attachments import ends_length, extra_length
from itgm.compression.compress import (
	_U,
	_prepare,
	_result_type,
	_Rewrite,
	_rewrite,
)
from itgm.compression.header import header_length
from itgm.compression.instances import Instance
from itgm.compression.scheme import Mode, Scheme
from itgm.errors import CompressionError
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
		# Unchecked instances that overlap can take out more than there is.
		sizes = (c for part in self.sizes.values() for c in part.values())
		if self.n < 1 or min(self.nu, self.nd, self.plus, self.minus, *sizes) < 0:
			raise CompressionError("the instances overlap")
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


def _compressed_stats(
	data: Graph, instances: tuple[Instance, ...], scheme: Scheme
) -> tuple[GraphStats, GraphType, _Rewrite]:
	rw = _rewrite(data, instances, scheme)
	counts = _Counts(_stats(data))
	t = scheme.data_type
	viewed = {
		p: scheme.ports is not None and t.labeling(p) is Labeling.NONE
		for p in (Part.UNDIRECTED, Part.DIRECTED)
	}
	for p, view in viewed.items():
		if view:  # every edge of the part gets label 0
			sizes = counts.sizes[p]
			total = sum(sizes.values())
			sizes.clear()
			sizes[1] = total
	vertex_sizes = counts.sizes[Part.VERTEX]
	unlabeled = scheme.data_type.vertex_labeling is Labeling.NONE
	if unlabeled:  # every vertex gets one label: 0, or Λ
		vertex_sizes.clear()
		vertex_sizes[1] = data.num_vertices
	else:
		for instance in instances:
			for v in instance.vertices:
				vertex_sizes[len(data.vertex_labels[v])] -= 1
	k = len(instances)
	counts.n += k - k * scheme.pattern.num_vertices + rw.bridges
	vertex_sizes[1] += (
		k + rw.bridges - (k * scheme.pattern.num_vertices if unlabeled else 0)
	)

	for e in rw.touched:
		edge = data.edges[e]
		counts.edge(edge, 1 if viewed[edge.part] else len(edge.labels), -1)
	for edge in rw.edges:
		counts.edge(edge, len(edge.labels), +1)
	return counts.stats(), _result_type(scheme, rw), rw


def _attachments_length(
	scheme: Scheme, rw: _Rewrite, k: int, theoretical: bool
) -> int | float:
	"""The bits of the attachments (lossless mode): only edges at instances have
	ends to send."""
	return ends_length(
		scheme, zip(rw.edges, rw.ends, strict=True), theoretical
	) + extra_length(scheme, rw.extra.values(), k, theoretical)


def _data_length(
	data: Graph,
	instances: tuple[Instance, ...],
	scheme: Scheme,
	config: CodeConfig,
	theoretical: bool,
) -> int | float:
	stats, t, rw = _compressed_stats(data, instances, scheme)
	code = GraphCode(t, scheme.compressed_alphabets, config)
	length = code.length_of(stats, theoretical)
	if scheme.mode.lossless:
		length += header_length(scheme.data_type, scheme.mode is Mode.LOSSLESS_PORTS)
	if scheme.mode is Mode.LOSSLESS:
		length += _attachments_length(scheme, rw, len(instances), theoretical)
	return length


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
	stats, t, _ = _compressed_stats(data, instances, scheme)
	return stats, t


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
	"""L(D | H): the codeword length of the compressed graph, plus the header in
	both lossless modes and the attachments in the ``lossless`` mode.

	The compressed graph is sent with the code of its type and alphabets (see
	:class:`~itgm.compression.scheme.Scheme`), which the receiver knows from the
	data's type, the data's alphabets and the pattern; the attachments follow it
	(see :mod:`~itgm.compression.attachments`).

	Declaring the same data with a more general ``graph_type`` changes this length
	by the same number of bits for every pattern and every choice of instances,
	except in the ``collapsing`` mode, which drops what the type forbids.
	"""
	return _backend.active().compressed_length(
		data,
		pattern,
		tuple(instances),
		mode,
		graph_type,
		config or CodeConfig(),
		theoretical,
		check,
	)


def _compressed_length(
	data: Graph,
	pattern: Graph,
	instances: tuple[Instance, ...],
	mode: Mode | str,
	graph_type: GraphType | None,
	config: CodeConfig,
	theoretical: bool,
	check: bool,
) -> int | float:
	"""The pure-Python :func:`compressed_length`."""
	scheme, instances = _prepare(data, pattern, instances, mode, graph_type, check)
	return _data_length(data, instances, scheme, config, theoretical)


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
	config = config or CodeConfig()
	compressed = compressed_length(
		data, pattern, instances, mode, graph_type, config, theoretical, check
	)
	data_type = data.minimal_type() if graph_type is None else graph_type
	data_code = GraphCode(data_type, data.alphabets, config)
	return Score(
		pattern=data_code.length_of(_stats(pattern), theoretical),
		data=compressed,
		uncompressed=data_code.length_of(_stats(data), theoretical),
	)

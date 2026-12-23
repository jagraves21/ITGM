"""Compressing a graph by disjoint instances of a pattern.

Every mode replaces each instance with one new vertex labeled ``Λ`` and removes
the instance's edges; the other edges at the instance's vertices are moved to
the new vertex. The modes differ in what else happens (see
:class:`~itgm.compression.scheme.Mode`).

Only edges at instance vertices change, so the work is done once, in
:func:`_rewrite`, which both :func:`compress` (to build the compressed graph)
and :func:`~itgm.compression.length.compressed_stats` (to count it without
building it) use. While rewriting, a data vertex ``v`` outside the instances
keeps its number ``v``, instance ``i`` becomes vertex ``n + i`` and bridge
``j`` (``lossless-ports`` mode) becomes ``n + k + j``; :func:`compress`
renumbers at the end.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

from itgm.compression.attachments import Attachments, End
from itgm.compression.header import content_type
from itgm.compression.instances import (
	Instance,
	check_instances,
	check_pattern,
	check_shapes,
)
from itgm.compression.ports import rewrite_ports
from itgm.compression.scheme import Mode, Scheme
from itgm.errors import CompressionError, GraphTypeError
from itgm.graphs.edges import DirectedEdge, Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.graphs.labels import Part


@dataclass(frozen=True)
class Compressed:
	"""The result of :func:`compress`.

	``graph`` is the compressed graph and ``graph_type`` the type its code uses.
	Its vertices are the data vertices outside every instance, in order, then one
	``Λ`` vertex per instance, in order, then any bridge vertices
	(``lossless-ports`` mode). ``attachments`` (lossless mode only) says where
	each edge was attached inside the instances.
	``vertex_map[v]`` is the compressed vertex that data vertex ``v`` became.
	``original_order`` lists, for each vertex of :meth:`decompress`'s result, the
	data vertex it is.
	"""

	graph: Graph
	graph_type: GraphType
	scheme: Scheme
	attachments: Attachments | None
	vertex_map: tuple[int, ...]
	original_order: tuple[int, ...]

	@property
	def mode(self) -> Mode:
		return self.scheme.mode

	@property
	def pattern(self) -> Graph:
		return self.scheme.pattern

	def decompress(self) -> Graph:
		"""The data graph rebuilt (lossless modes only), numbered as
		:attr:`original_order` says."""
		from itgm.compression.decompress import decompress

		if not self.mode.lossless:
			raise CompressionError(f"{self.mode.value} compression is lossy")
		s = self.scheme
		return decompress(
			self.graph,
			self.attachments,
			s.pattern,
			s.data_type,
			s.alphabets,
			s.content,
		)


class _U(NamedTuple):
	"""A rewritten undirected edge, unchecked (cheaper than an UndirectedEdge)."""

	vertices: frozenset[int]
	labels: frozenset[int]

	part = Part.UNDIRECTED

	@property
	def is_loop(self) -> bool:
		return len(self.vertices) == 1

	def endpoint_key(self) -> tuple:
		return (0, tuple(sorted(self.vertices)), ())

	def sort_key(self) -> tuple:
		return (*self.endpoint_key(), tuple(sorted(self.labels)))


class _D(NamedTuple):
	"""A rewritten directed edge, unchecked (cheaper than a DirectedEdge)."""

	tail: frozenset[int]
	head: frozenset[int]
	labels: frozenset[int]

	part = Part.DIRECTED

	@property
	def is_loop(self) -> bool:
		return not self.tail.isdisjoint(self.head)

	def endpoint_key(self) -> tuple:
		return (1, tuple(sorted(self.tail)), tuple(sorted(self.head)))

	def sort_key(self) -> tuple:
		return (*self.endpoint_key(), tuple(sorted(self.labels)))


_Rewritten = _U | _D


@dataclass
class _Rewrite:
	"""The edges at the instances, rewritten (see the module docstring)."""

	touched: set[int]
	edges: list[_Rewritten]
	ends: list[tuple[End, ...]] | None  # lossless: one entry per edge
	extra: dict[int, tuple[frozenset[int], ...]] | None  # lossless: by instance
	parallel: bool  # collapsing only: whether distinct parallel edges remain
	bridges: int = 0  # lossless-ports only: how many bridge vertices


def _data_type(data: Graph, graph_type: GraphType | None) -> GraphType:
	if graph_type is None:
		return data.minimal_type()
	if not isinstance(graph_type, GraphType):
		raise CompressionError(f"graph_type must be a GraphType, got {graph_type!r}")
	try:
		data.validate(graph_type)
	except GraphTypeError as exc:
		raise CompressionError(f"the data does not fit graph_type: {exc}") from None
	return graph_type


def _prepare(
	data: Graph,
	pattern: Graph,
	instances: Sequence[Instance],
	mode: Mode | str,
	graph_type: GraphType | None,
	check: bool,
) -> tuple[Scheme, tuple[Instance, ...]]:
	if not isinstance(data, Graph):
		raise CompressionError(f"the data must be a Graph, got {data!r}")
	t = _data_type(data, graph_type)
	instances = tuple(instances)
	if check:
		check_pattern(pattern, data, t)
		check_instances(data, pattern, instances, t)
	else:
		check_shapes(data, pattern, instances)
	content = content_type(data, t)
	return Scheme.of(pattern, t, data.alphabets, mode, content), instances


class _Outside(dict):
	"""A dict from data vertices that gives -1 for a vertex in no instance.

	It keeps :func:`_rewrite`'s cost independent of the size of the data.
	"""

	def __missing__(self, _vertex: int) -> int:
		return -1


def _rewrite(data: Graph, instances: tuple[Instance, ...], scheme: Scheme) -> _Rewrite:
	n = data.num_vertices
	pattern = scheme.pattern
	lossless = scheme.mode is Mode.LOSSLESS
	inst = _Outside()
	port = _Outside()
	instance_edge: dict[int, tuple[int, int]] = {}
	touched: set[int] = set()
	for i, instance in enumerate(instances):
		for x, v in enumerate(instance.vertices):
			inst[v] = i
			port[v] = x
			touched.update(data.incident_edges(v))
		for j, e in enumerate(instance.edges):
			instance_edge[e] = (i, j)

	def image(vertices: frozenset[int]) -> frozenset[int]:
		return frozenset(v if inst[v] < 0 else n + inst[v] for v in vertices)

	if scheme.mode is Mode.LOSSLESS_PORTS:
		edges, bridges = rewrite_ports(
			scheme, data, instances, inst, port, instance_edge, touched
		)
		return _Rewrite(touched, edges, None, None, False, bridges)

	def end(vertices: frozenset[int]) -> End:
		groups: dict[int, set[int]] = {}
		for v in vertices:
			if inst[v] >= 0:
				groups.setdefault(n + inst[v], set()).add(port[v])
		return tuple(sorted((v, frozenset(ports)) for v, ports in groups.items()))

	edges: list[_Rewritten] = []
	ends: list[tuple[End, ...]] = []
	extra: dict[int, list[frozenset[int]]] = {}
	for e in sorted(touched):
		edge = data.edges[e]
		if e in instance_edge:
			if lossless and scheme.multi_labeled(edge.part):
				i, j = instance_edge[e]
				more = edge.labels - pattern.edges[j].labels
				if more:
					sets = extra.setdefault(i, _no_extra(pattern))
					sets[pattern.num_vertices + j] = more
			continue
		if isinstance(edge, UndirectedEdge):
			edges.append(_U(image(edge.vertices), edge.labels))
			if lossless:
				ends.append((end(edge.vertices),))
		else:
			edges.append(_D(image(edge.tail), image(edge.head), edge.labels))
			if lossless:
				ends.append((end(edge.tail), end(edge.head)))

	if lossless and scheme.multi_labeled(Part.VERTEX):
		for i, instance in enumerate(instances):
			for x, v in enumerate(instance.vertices):
				more = data.vertex_labels[v] - pattern.vertex_labels[x]
				if more:
					extra.setdefault(i, _no_extra(pattern))[x] = more

	parallel = False
	if scheme.mode is Mode.COLLAPSING:
		edges, parallel = _collapse(edges, scheme.data_type)
	return _Rewrite(
		touched,
		edges,
		ends if lossless else None,
		{i: tuple(s) for i, s in extra.items()} if lossless else None,
		parallel,
	)


def _no_extra(pattern: Graph) -> list[frozenset[int]]:
	return [frozenset()] * (pattern.num_vertices + pattern.num_edges())


def _collapse(edges: list[_Rewritten], t: GraphType) -> tuple[list[_Rewritten], bool]:
	"""Drop loops the type forbids; in a simple type, merge identical edges.

	Returns the edges left and whether two of them are still parallel (with
	different labels), which makes the compressed graph a multigraph.
	"""
	if not t.loops:
		edges = [e for e in edges if not e.is_loop]
	if t.multi:
		return edges, False
	seen: set[tuple] = set()
	kept: list[_Rewritten] = []
	for e in edges:
		key = e.sort_key()
		if key not in seen:
			seen.add(key)
			kept.append(e)
	ends = [e.endpoint_key() for e in kept]
	return kept, len(set(ends)) < len(ends)


def compress(
	data: Graph,
	pattern: Graph,
	instances: Sequence[Instance],
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	check: bool = True,
) -> Compressed:
	"""Compress ``data`` by disjoint ``instances`` of ``pattern``.

	``graph_type`` is the data's type, which fixes the compressed graph's type;
	it defaults to the data's minimal type. With ``check=False`` the pattern and
	instances are trusted, except that the instances' numbers must be in range (see
	:func:`~itgm.compression.instances.check_instances` and
	:func:`~itgm.compression.instances.check_shapes`).
	"""
	scheme, instances = _prepare(data, pattern, instances, mode, graph_type, check)
	rw = _rewrite(data, instances, scheme)
	n, k = data.num_vertices, len(instances)

	inst = [-1] * n
	for i, instance in enumerate(instances):
		for v in instance.vertices:
			inst[v] = i
	outside = [v for v in range(n) if inst[v] < 0]
	m = len(outside)
	new = [0] * (n + k + rw.bridges)
	for r, v in enumerate(outside):
		new[v] = r
	for i in range(k + rw.bridges):
		new[n + i] = m + i
	vertex_map = tuple(new[v] if inst[v] < 0 else m + inst[v] for v in range(n))

	vertex_labels = [scheme.view_vertex_labels(data.vertex_labels[v]) for v in outside]
	vertex_labels += [frozenset({scheme.lam})] * k
	if rw.bridges:
		vertex_labels += [frozenset({scheme.ports.bridge})] * rw.bridges

	edges: list[Edge] = []
	ends: list[tuple[End, ...]] = []
	for e, edge in enumerate(data.edges):
		if e not in rw.touched:
			labels = scheme.view_edge_labels(edge.part, edge.labels)
			edges.append(_renumber(edge, new, labels))
			ends.append(((),) if isinstance(edge, UndirectedEdge) else ((), ()))
	edges.extend(_renumber(edge, new, edge.labels) for edge in rw.edges)

	attachments = None
	if rw.ends is not None:
		ends.extend(
			tuple(tuple((new[v], ports) for v, ports in side) for side in sides)
			for sides in rw.ends
		)
		extra = {m + i: sets for i, sets in rw.extra.items()}
		attachments = Attachments(tuple(ends), extra)

	graph = Graph(len(vertex_labels), edges, vertex_labels, scheme.compressed_alphabets)
	order = tuple(outside) + tuple(v for inst_ in instances for v in inst_.vertices)
	return Compressed(
		graph, _result_type(scheme, rw), scheme, attachments, vertex_map, order
	)


def _result_type(scheme: Scheme, rw: _Rewrite) -> GraphType:
	t = scheme.compressed_type
	if rw.parallel:
		t = replace(t, multi=True)
	return t


def _renumber(edge: Edge | _Rewritten, new: list[int], labels) -> Edge:
	if isinstance(edge, (UndirectedEdge, _U)):
		return UndirectedEdge({new[v] for v in edge.vertices}, labels)
	return DirectedEdge(
		{new[v] for v in edge.tail}, {new[v] for v in edge.head}, labels
	)

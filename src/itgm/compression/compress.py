"""Compressing a graph by disjoint instances of a pattern.

Every mode replaces each instance with one new vertex labeled ``Λ`` and removes
the instance's edges. The modes differ in what happens to the other edges at the
instance's vertices (see :class:`~itgm.compression.scheme.Mode`).

Only edges at instance vertices change, so the work is done once, in
:func:`_rewrite`, which both :func:`compress` (to build the compressed graph)
and :func:`~itgm.compression.length.compressed_stats` (to count it without
building it) use. While rewriting, a data vertex ``v`` outside the instances
keeps its number ``v``, instance ``i`` becomes vertex ``n + i`` and bridge ``j``
becomes vertex ``n + k + j``; :func:`compress` renumbers at the end.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

from itgm.compression.instances import Instance, check_instances, check_pattern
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
	``Λ`` vertex per instance, in order, then any bridge vertices.
	``vertex_map[v]`` is the compressed vertex that data vertex ``v`` became.
	``original_order`` lists, for each vertex of :meth:`decompress`'s result, the
	data vertex it is.
	"""

	graph: Graph
	graph_type: GraphType
	scheme: Scheme
	vertex_map: tuple[int, ...]
	original_order: tuple[int, ...]

	@property
	def mode(self) -> Mode:
		return self.scheme.mode

	@property
	def pattern(self) -> Graph:
		return self.scheme.pattern

	def decompress(self) -> Graph:
		"""The data graph rebuilt from the compressed graph (lossless mode only).

		Its vertices are numbered as :attr:`original_order` says.
		"""
		from itgm.compression.decompress import decompress

		s = self.scheme
		return decompress(self.graph, s.pattern, s.data_type, s.alphabets)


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
	num_bridges: int
	parallel: bool  # collapsing only: whether distinct parallel edges remain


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
	return Scheme.of(pattern, t, data.alphabets, mode), instances


def _group(
	vertices: frozenset[int], inst: list[int], port: list[int], lam: int
) -> tuple[set[int], dict[int, set[int]]]:
	"""Split ``vertices`` into outside vertices and ``{instance: ports}``."""
	outside: set[int] = set()
	groups: dict[int, set[int]] = {}
	for v in vertices:
		i = inst[v]
		if i < 0:
			outside.add(v)
		else:
			groups.setdefault(i, set()).add(port[v])
	return outside, groups


def _ambiguous(groups: dict[int, set[int]]) -> bool:
	"""Whether instances on one side of an edge have different port sets."""
	if len(groups) < 2:
		return False
	it = iter(groups.values())
	first = next(it)
	return any(ports != first for ports in it)


def _rewrite(data: Graph, instances: tuple[Instance, ...], scheme: Scheme) -> _Rewrite:
	n, k = data.num_vertices, len(instances)
	mode = scheme.mode
	pattern = scheme.pattern
	inst = [-1] * n
	port = [-1] * n
	instance_edge: dict[int, tuple[int, int]] = {}
	touched: set[int] = set()
	for i, instance in enumerate(instances):
		for x, v in enumerate(instance.vertices):
			inst[v] = i
			port[v] = x
			touched.update(data.incident_edges(v))
		for j, e in enumerate(instance.edges):
			instance_edge[e] = (i, j)

	edges: list[_Rewritten] = []
	bridges = 0
	lossless = mode is Mode.LOSSLESS

	for e in sorted(touched):
		edge = data.edges[e]
		if e in instance_edge:
			if lossless:
				i, j = instance_edge[e]
				extra = edge.labels - pattern.edges[j].labels
				if extra:
					_, ref = scheme.pattern_edge_index[j]
					edges.append(_loop(edge.part, n + i, extra | {ref}))
			continue
		if not lossless:
			edges.append(_lossy_image(edge, inst, n))
			continue
		own = scheme.view_edge_labels(edge.part, edge.labels)
		if isinstance(edge, UndirectedEdge):
			outside, groups = _group(edge.vertices, inst, port, n)
			if not groups:  # cannot happen for a touched edge
				edges.append(_U(edge.vertices, own))
				continue
			if _ambiguous(groups):
				b = n + k + bridges
				bridges += 1
				edges.append(_U(frozenset(outside | {b}), own))
				for i, ports in groups.items():
					labels = {scheme.port(Part.UNDIRECTED, x) for x in ports}
					edges.append(_U(frozenset({b, n + i}), frozenset(labels)))
				continue
			ports = next(iter(groups.values()))
			labels = own | {scheme.port(Part.UNDIRECTED, x) for x in ports}
			edges.append(_U(frozenset(outside | {n + i for i in groups}), labels))
		else:
			tail_out, tail_groups = _group(edge.tail, inst, port, n)
			head_out, head_groups = _group(edge.head, inst, port, n)
			if _ambiguous(tail_groups) or _ambiguous(head_groups):
				b = n + k + bridges
				bridges += 1
				tail = tail_out | ({b} if tail_groups else set())
				head = head_out | ({b} if head_groups else set())
				edges.append(_D(frozenset(tail), frozenset(head), own))
				for i in sorted(set(tail_groups) | set(head_groups)):
					labels = {
						scheme.port(Part.DIRECTED, x) for x in tail_groups.get(i, ())
					} | {
						scheme.port(Part.DIRECTED, x, head=True)
						for x in head_groups.get(i, ())
					}
					edges.append(
						_D(frozenset({b}), frozenset({n + i}), frozenset(labels))
					)
				continue
			labels = set(own)
			if tail_groups:
				ports = next(iter(tail_groups.values()))
				labels |= {scheme.port(Part.DIRECTED, x) for x in ports}
			if head_groups:
				ports = next(iter(head_groups.values()))
				labels |= {scheme.port(Part.DIRECTED, x, head=True) for x in ports}
			edges.append(
				_D(
					frozenset(tail_out | {n + i for i in tail_groups}),
					frozenset(head_out | {n + i for i in head_groups}),
					frozenset(labels),
				)
			)

	if lossless and scheme.copies is not None:
		host, base = scheme.copies
		for i, instance in enumerate(instances):
			for x, v in enumerate(instance.vertices):
				extra = data.vertex_labels[v] - pattern.vertex_labels[x]
				if extra:
					labels = {base + label for label in extra}
					labels.add(scheme.port(host, x))
					edges.append(_loop(host, n + i, labels))

	parallel = False
	if mode is Mode.COLLAPSING:
		edges, parallel = _collapse(edges, scheme.data_type)
	return _Rewrite(touched, edges, bridges, parallel)


def _loop(part: Part, v: int, labels) -> _Rewritten:
	labels = frozenset(labels)
	if part is Part.UNDIRECTED:
		return _U(frozenset({v}), labels)
	return _D(frozenset({v}), frozenset({v}), labels)


def _lossy_image(edge: Edge, inst: list[int], n: int) -> _Rewritten:
	def image(vertices: frozenset[int]) -> frozenset[int]:
		return frozenset(v if inst[v] < 0 else n + inst[v] for v in vertices)

	if isinstance(edge, UndirectedEdge):
		return _U(image(edge.vertices), edge.labels)
	return _D(image(edge.tail), image(edge.head), edge.labels)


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

	``graph_type`` is the data's type, which fixes the compressed graph's type
	and labels; it defaults to the data's minimal type. With ``check=False`` the
	pattern and instances are trusted (see
	:func:`~itgm.compression.instances.check_instances`).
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
	new = [0] * (n + k + rw.num_bridges)
	for r, v in enumerate(outside):
		new[v] = r
	for j in range(k + rw.num_bridges):
		new[n + j] = m + j
	vertex_map = tuple(new[v] if inst[v] < 0 else m + inst[v] for v in range(n))

	vertex_labels = [scheme.view_vertex_labels(data.vertex_labels[v]) for v in outside]
	vertex_labels += [frozenset({scheme.lam})] * k
	vertex_labels += [frozenset({scheme.bridge})] * rw.num_bridges

	edges: list[Edge] = []
	for e, edge in enumerate(data.edges):
		if e not in rw.touched:
			labels = scheme.view_edge_labels(edge.part, edge.labels)
			edges.append(_renumber(edge, new, labels))
	edges.extend(_renumber(edge, new, edge.labels) for edge in rw.edges)

	graph = Graph(len(vertex_labels), edges, vertex_labels, scheme.compressed_alphabets)
	order = tuple(outside) + tuple(v for inst_ in instances for v in inst_.vertices)
	return Compressed(graph, _result_type(scheme, rw), scheme, vertex_map, order)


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

"""Rebuilding a data graph from a losslessly compressed graph and the pattern.

The receiver knows the pattern, the data's type and its alphabets, and so the
:class:`~itgm.compression.scheme.Scheme`. Every ``Λ`` vertex is replaced by a
copy of the pattern, and every edge's ports say which copy's vertices it was
attached to. The rebuilt graph's vertices are the compressed graph's other
vertices, in order, then one block of pattern vertices per ``Λ`` vertex, in
order. It is the data graph up to this renumbering (see
:attr:`~itgm.compression.compress.Compressed.original_order`).
"""

from __future__ import annotations

from itgm.compression.scheme import Mode, Scheme
from itgm.errors import CompressionError, GraphError
from itgm.graphs.edges import DirectedEdge, Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.graphs.labels import Alphabets, Part


class _Labels:
	"""Sorts one part's labels into the blocks the scheme defines."""

	def __init__(self, scheme: Scheme, part: Part) -> None:
		p = scheme.pattern.num_vertices
		self.base = scheme.edge_base.get(part, 0)
		self.port = scheme.ports.get(part)
		self.head = scheme.head_ports if part is Part.DIRECTED else None
		self.p = p
		self.refs = {
			label: k for k, (q, label) in scheme.pattern_edge_index.items() if q is part
		}
		copies = scheme.copies
		self.copy_base = copies[1] if copies is not None and copies[0] is part else None

	def split(self, labels: frozenset[int]):
		"""``(own, ports, head ports, pattern edges, copies)`` of a label set."""
		own, ports, heads, refs, copies = set(), set(), set(), [], set()
		for label in labels:
			if label < self.base:
				own.add(label)
			elif self.port is not None and label < self.port + self.p:
				ports.add(label - self.port)
			elif self.head is not None and label < self.head + self.p:
				heads.add(label - self.head)
			elif label in self.refs:
				refs.append(self.refs[label])
			elif self.copy_base is not None and label >= self.copy_base:
				copies.add(label - self.copy_base)
			else:
				raise CompressionError(f"label {label} has no meaning here")
		return own, ports, heads, refs, copies


def decompress(
	graph: Graph, pattern: Graph, data_type: GraphType, alphabets: Alphabets
) -> Graph:
	"""Rebuild the data graph from a losslessly compressed ``graph``.

	``pattern``, ``data_type`` and ``alphabets`` must be the ones the graph was
	compressed with. Raises :class:`~itgm.errors.CompressionError` if ``graph``
	is not a lossless compression under them.
	"""
	if not isinstance(graph, Graph):
		raise CompressionError(f"expected a Graph, got {graph!r}")
	scheme = Scheme.of(pattern, data_type, alphabets, Mode.LOSSLESS)
	for part in Part:
		if graph.alphabets.size(part) > scheme.compressed_alphabets.size(part):
			raise CompressionError(
				f"the {part.value} alphabet of the compressed graph is too large"
			)
	try:
		return _decompress(graph, scheme)
	except GraphError as exc:
		raise CompressionError(f"not a lossless compression: {exc}") from None


def _decompress(graph: Graph, scheme: Scheme) -> Graph:
	pattern = scheme.pattern
	p = pattern.num_vertices
	lam = frozenset({scheme.lam})
	bridge = frozenset({scheme.bridge})

	# Vertices: outside vertices keep their order, then one block per Λ vertex.
	kind = []  # "o", "l" or "b"
	outside: list[int] = []
	lams: list[int] = []
	for v, labels in enumerate(graph.vertex_labels):
		if labels == lam:
			kind.append("l")
			lams.append(v)
		elif labels == bridge:
			kind.append("b")
		elif scheme.lam in labels or scheme.bridge in labels:
			raise CompressionError(f"vertex {v} mixes Λ or β with other labels")
		else:
			kind.append("o")
			outside.append(v)
	m = len(outside)
	new_outside = {v: r for r, v in enumerate(outside)}
	block = {v: m + r * p for r, v in enumerate(lams)}

	vertex_labels = [
		scheme.unview_vertex_labels(graph.vertex_labels[v]) for v in outside
	]
	for _ in lams:
		vertex_labels.extend(set(s) for s in pattern.vertex_labels)

	# The pattern's edges, once per instance; leftover labels are added later.
	edges: list[list] = []  # [edge, extra labels]
	instance_edge: dict[tuple[int, int], int] = {}
	for v in lams:
		base = block[v]
		for k, h in enumerate(pattern.edges):
			instance_edge[(v, k)] = len(edges)
			if isinstance(h, UndirectedEdge):
				e: Edge = UndirectedEdge({base + x for x in h.vertices}, h.labels)
			else:
				e = DirectedEdge(
					{base + x for x in h.tail}, {base + x for x in h.head}, h.labels
				)
			edges.append([e, set()])

	sorters = {part: _Labels(scheme, part) for part in (Part.UNDIRECTED, Part.DIRECTED)}

	def expand(vertices, ports: set[int]) -> set[int]:
		"""Replace outside vertices by their new numbers and Λ vertices by ports."""
		out: set[int] = set()
		if ports and not any(kind[v] == "l" for v in vertices):
			raise CompressionError("an edge has ports but no Λ vertex for them")
		for v in vertices:
			if kind[v] == "o":
				out.add(new_outside[v])
			elif kind[v] == "l":
				if not ports:
					raise CompressionError(f"an edge at Λ vertex {v} has no port")
				out.update(block[v] + x for x in ports)
			else:
				raise CompressionError(f"bridge vertex {v} in an unexpected place")
		return out

	def loop_vertex(e: Edge) -> int:
		if isinstance(e, UndirectedEdge):
			vs = e.vertices
		else:
			vs = e.tail if e.tail == e.head else frozenset()
		if len(vs) != 1 or kind[next(iter(vs))] != "l":
			raise CompressionError(f"{e!r} should be a loop on a Λ vertex")
		return next(iter(vs))

	at_bridge: dict[int, list[Edge]] = {}
	for e in graph.edges:
		bridges = [v for v in e.all_vertices() if kind[v] == "b"]
		if bridges:
			if len(bridges) > 1:
				raise CompressionError(f"{e!r} joins two bridge vertices")
			at_bridge.setdefault(bridges[0], []).append(e)
			continue
		own, ports, heads, refs, copies = sorters[e.part].split(e.labels)
		if refs:
			v = loop_vertex(e)
			if len(refs) != 1 or ports or heads or copies:
				raise CompressionError(f"{e!r} is not a leftover-labels loop")
			edges[instance_edge[(v, refs[0])]][1].update(own)
			continue
		if copies:
			v = loop_vertex(e)
			xs = ports | heads
			if own or len(xs) != 1:
				raise CompressionError(f"{e!r} is not a vertex-labels loop")
			vertex_labels[block[v] + next(iter(xs))].update(copies)
			continue
		labels = scheme.unview_edge_labels(e.part, frozenset(own))
		if isinstance(e, UndirectedEdge):
			edges.append([UndirectedEdge(expand(e.vertices, ports), labels), set()])
		else:
			tail, head = expand(e.tail, ports), expand(e.head, heads)
			edges.append([DirectedEdge(tail, head, labels), set()])

	for b, incident in at_bridge.items():
		edges.append([_unbridge(b, incident, kind, sorters, scheme, expand), set()])

	final = []
	for e, extra in edges:
		if extra:
			labels = e.labels | extra
			if isinstance(e, UndirectedEdge):
				e = UndirectedEdge(e.vertices, labels)
			else:
				e = DirectedEdge(e.tail, e.head, labels)
		final.append(e)
	return Graph(len(vertex_labels), final, vertex_labels, scheme.alphabets)


def _unbridge(b, incident, kind, sorters, scheme, expand) -> Edge:
	"""The data edge behind bridge vertex ``b`` and the edges at it."""
	main = [e for e in incident if not any(kind[v] == "l" for v in e.all_vertices())]
	if len(main) != 1:
		raise CompressionError(f"bridge vertex {b} needs exactly one main edge")
	(edge,) = main
	sorter = sorters[edge.part]
	own, ports, heads, refs, copies = sorter.split(edge.labels)
	if ports or heads or refs or copies:
		raise CompressionError(f"the main edge at bridge vertex {b} has ports")
	labels = scheme.unview_edge_labels(edge.part, frozenset(own))
	directed = isinstance(edge, DirectedEdge)
	tail: set[int] = set()
	head: set[int] = set()
	for c in incident:
		if c is edge:
			continue
		if c.part is not edge.part:
			raise CompressionError(f"edges at bridge vertex {b} mix kinds")
		lams = [v for v in c.all_vertices() if kind[v] == "l"]
		if len(lams) != 1 or c.all_vertices() != frozenset({b, lams[0]}):
			raise CompressionError(f"{c!r} is not a connector of bridge vertex {b}")
		if directed and (c.tail != frozenset({b}) or c.head != frozenset({lams[0]})):
			raise CompressionError(f"{c!r} is not a connector of bridge vertex {b}")
		c_own, c_ports, c_heads, c_refs, c_copies = sorter.split(c.labels)
		if c_own or c_refs or c_copies or not (c_ports or c_heads):
			raise CompressionError(f"{c!r} is not a connector of bridge vertex {b}")
		tail |= expand(lams, c_ports) if c_ports else set()
		head |= expand(lams, c_heads) if c_heads else set()
	if directed:
		tail |= expand(edge.tail - {b}, set())
		head |= expand(edge.head - {b}, set())
		return DirectedEdge(tail, head, labels)
	return UndirectedEdge(tail | expand(edge.vertices - {b}, set()), labels)

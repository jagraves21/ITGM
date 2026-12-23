"""Rebuilding a data graph from a losslessly compressed graph and the pattern.

The receiver knows the pattern, the data's type and its alphabets, and so the
:class:`~itgm.compression.scheme.Scheme`. Every ``Λ`` vertex is replaced by a
copy of the pattern, and the attachments (or, in the ``lossless-ports`` mode,
the port labels) say which of the copy's vertices each edge at it was attached
to. The rebuilt graph's vertices are the compressed
graph's other vertices, in order, then one block of pattern vertices per ``Λ``
vertex, in order. It is the data graph up to this renumbering (see
:attr:`~itgm.compression.compress.Compressed.original_order`).
"""

from __future__ import annotations

from itgm.compression.attachments import Attachments, lam_vertices
from itgm.compression.ports import decompress_ports
from itgm.compression.scheme import Mode, Scheme
from itgm.errors import CompressionError, GraphError
from itgm.graphs.edges import DirectedEdge, Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.graphs.labels import Alphabets


def decompress(
	graph: Graph,
	attachments: Attachments | None,
	pattern: Graph,
	data_type: GraphType,
	alphabets: Alphabets,
	content: GraphType | None = None,
) -> Graph:
	"""Rebuild the data graph from a losslessly compressed ``graph``.

	``attachments`` is ``None`` for a graph compressed with port labels (the
	``lossless-ports`` mode). ``pattern``, ``data_type`` and ``alphabets`` must
	be the ones the graph was compressed with. ``content`` is the data's content
	type (:attr:`~itgm.compression.scheme.Scheme.content`); it is needed only when
	``data_type`` allows more than the data uses. Raises
	:class:`~itgm.errors.CompressionError` if ``graph`` and ``attachments`` do not
	fit them.
	"""
	if not isinstance(graph, Graph):
		raise CompressionError(f"expected a Graph, got {graph!r}")
	if attachments is None:
		scheme = Scheme.of(pattern, data_type, alphabets, Mode.LOSSLESS_PORTS, content)
		try:
			return decompress_ports(graph, scheme)
		except GraphError as exc:
			raise CompressionError(f"not a lossless compression: {exc}") from None
	if not isinstance(attachments, Attachments):
		raise CompressionError(f"expected Attachments, got {attachments!r}")
	scheme = Scheme.of(pattern, data_type, alphabets, Mode.LOSSLESS, content)
	if len(attachments.ends) != graph.num_edges():
		raise CompressionError(
			f"{len(attachments.ends)} attachments for {graph.num_edges()} edges"
		)
	try:
		return _decompress(graph, attachments, scheme)
	except GraphError as exc:
		raise CompressionError(f"not a lossless compression: {exc}") from None


def _decompress(graph: Graph, attachments: Attachments, scheme: Scheme) -> Graph:
	pattern = scheme.pattern
	p = pattern.num_vertices
	lams = lam_vertices(graph, scheme)
	is_lam = set(lams)
	outside = [v for v in range(graph.num_vertices) if v not in is_lam]
	m = len(outside)
	new = {v: r for r, v in enumerate(outside)}
	block = {v: m + r * p for r, v in enumerate(lams)}
	extra = attachments.extra
	unknown = set(extra) - is_lam
	if unknown:
		raise CompressionError(f"extra labels for vertex {min(unknown)}, not a Λ")

	vertex_labels = [
		scheme.unview_vertex_labels(graph.vertex_labels[v]) for v in outside
	]
	for v in lams:
		more = extra.get(v, ())
		for x, labels in enumerate(pattern.vertex_labels):
			vertex_labels.append(labels | more[x] if more else labels)

	edges: list[Edge] = []
	for v in lams:
		base = block[v]
		more = extra.get(v, ())
		for k, h in enumerate(pattern.edges):
			labels = h.labels | more[p + k] if more else h.labels
			if isinstance(h, UndirectedEdge):
				edges.append(UndirectedEdge({base + x for x in h.vertices}, labels))
			else:
				edges.append(
					DirectedEdge(
						{base + x for x in h.tail}, {base + x for x in h.head}, labels
					)
				)

	def expand(vertices: frozenset[int], end) -> set[int]:
		ports = dict(end)
		if set(ports) != vertices & is_lam:
			raise CompressionError(
				"an edge's attachments do not name exactly its Λ vertices"
			)
		out: set[int] = set()
		for v in vertices:
			if v in is_lam:
				if not ports[v] or max(ports[v]) >= p:
					raise CompressionError(f"bad pattern vertices {set(ports[v])}")
				out.update(block[v] + x for x in ports[v])
			else:
				out.add(new[v])
		return out

	for edge, sides in zip(graph.edges, attachments.ends, strict=True):
		if isinstance(edge, UndirectedEdge):
			if len(sides) != 1:
				raise CompressionError("an undirected edge needs one end")
			edges.append(UndirectedEdge(expand(edge.vertices, sides[0]), edge.labels))
		else:
			if len(sides) != 2:
				raise CompressionError(
					"a directed edge needs a tail end and a head end"
				)
			tail, head = expand(edge.tail, sides[0]), expand(edge.head, sides[1])
			edges.append(DirectedEdge(tail, head, edge.labels))
	return Graph(len(vertex_labels), edges, vertex_labels, scheme.alphabets)

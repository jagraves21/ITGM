"""Port labels: the other way to make compression lossless.

The ``lossless-ports`` mode puts the attachments into the compressed graph
itself, as new labels, instead of sending them after it (see
:mod:`~itgm.compression.attachments`). The compressed graph alone then says how
to rebuild the data graph. New labels are appended after a part's own labels, in
this order:

=============  ==================================================================
Part           Labels
=============  ==================================================================
vertex         the data's labels; ``Λ`` (an instance); ``β`` (a bridge)
undirected     the data's labels; one *port* per pattern vertex; one
               *pattern-edge* label per undirected pattern edge (if the part is
               multi-labeled); one *vertex-label copy* per vertex label (if the
               vertices are multi-labeled and the data has undirected edges)
directed       the data's labels; one *tail port* per pattern vertex; one *head
               port* per pattern vertex; one pattern-edge label per directed
               pattern edge (if multi-labeled); vertex-label copies (if the
               vertices are multi-labeled and the data has only directed edges)
=============  ==================================================================

An edge at a ``Λ`` vertex carries the ports of the pattern vertices it was
attached to. When an edge meets several instances on one side, at different
pattern vertices, the ports cannot say which belongs to which instance; the edge
then goes to a new *bridge* vertex ``β``, joined to each instance by one edge
that carries that instance's ports. Labels an instance has beyond the pattern's
(multi-labeled parts only) go on a loop at its ``Λ`` vertex: the extra labels of
pattern edge ``k`` with ``k``'s pattern-edge label, and the extra labels of
pattern vertex ``x`` as vertex-label copies with ``x``'s port.

The compressed graph's edges are therefore multi-labeled, and an edge part that
is unlabeled in the data is first viewed as labeled with label 0, as
:meth:`~itgm.graphs.graph.Graph.as_type` does.

"Multi-labeled" and "only directed edges" above are about what the data contains,
not its declared type; the receiver learns it from the codeword's header (see
:mod:`~itgm.compression.header`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from itgm.errors import CompressionError
from itgm.graphs.edges import DirectedEdge, Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, Part


@dataclass(frozen=True)
class PortLayout:
	"""Where each block of new labels starts (see the module docstring).

	A block that is not used is missing from its dictionary, or ``None``.
	"""

	bridge: int
	edge_base: dict[Part, int]
	ports: dict[Part, int]
	head_ports: int | None
	copies: tuple[Part, int] | None
	pattern_edge_index: dict[int, tuple[Part, int]]
	alphabets: Alphabets

	@classmethod
	def of(
		cls,
		t: GraphType,
		content: GraphType,
		a: Alphabets,
		pattern: Graph,
		lam: int,
	) -> PortLayout:
		"""The layout for data of type ``t`` with content type ``content``."""
		has_u = t.directedness is not Directedness.DIRECTED
		has_d = t.directedness is not Directedness.UNDIRECTED
		p = pattern.num_vertices
		all_directed = content.directedness is Directedness.DIRECTED
		host = Part.DIRECTED if all_directed else Part.UNDIRECTED
		edge_base: dict[Part, int] = {}
		ports: dict[Part, int] = {}
		head_ports = None
		copies = None
		index: dict[int, tuple[Part, int]] = {}
		sizes = {Part.UNDIRECTED: a.undirected, Part.DIRECTED: a.directed}
		for part, present, cols in (
			(Part.UNDIRECTED, has_u, pattern.undirected_edges()),
			(Part.DIRECTED, has_d, pattern.directed_edges()),
		):
			if not present:
				continue
			size = max(1, sizes[part])  # label 0, if unlabeled or without edges
			edge_base[part] = size
			ports[part] = size
			size += p
			if part is Part.DIRECTED:
				head_ports = size
				size += p
			if content.labeling(part) is Labeling.MULTI:
				for j, k in enumerate(cols):
					index[k] = (part, size + j)
				size += len(cols)
			if content.vertex_labeling is Labeling.MULTI and part is host:
				copies = (part, size)
				size += a.vertex
			sizes[part] = size
		return cls(
			bridge=lam + 1,
			edge_base=edge_base,
			ports=ports,
			head_ports=head_ports,
			copies=copies,
			pattern_edge_index=index,
			alphabets=Alphabets(lam + 2, sizes[Part.UNDIRECTED], sizes[Part.DIRECTED]),
		)

	@staticmethod
	def compressed_type(t: GraphType) -> GraphType:
		"""The type of the compressed graph: every present edge part becomes
		multi-labeled (the vertex labels and parallel edges are set by the
		scheme)."""
		from dataclasses import replace

		has_u = t.directedness is not Directedness.DIRECTED
		has_d = t.directedness is not Directedness.UNDIRECTED
		return replace(
			t,
			undirected_labeling=Labeling.MULTI if has_u else t.undirected_labeling,
			directed_labeling=Labeling.MULTI if has_d else t.directed_labeling,
		)

	def port(self, part: Part, x: int, head: bool = False) -> int:
		"""The port label of pattern vertex ``x`` (as a head, for ``head``)."""
		if head:
			return self.head_ports + x  # type: ignore[operator]
		return self.ports[part] + x


# -- compressing -----------------------------------------------------------------------


def _group(
	vertices: frozenset[int], inst: Mapping[int, int], port: Mapping[int, int]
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


def rewrite_ports(scheme, data: Graph, instances, inst, port, instance_edge, touched):
	"""The edges at the instances with port labels, and the number of bridges.

	Vertex ``v`` outside the instances keeps its number, instance ``i`` is
	``n + i`` and bridge ``j`` is ``n + k + j``. Returns ``(edges, bridges)``,
	with edges as the unchecked tuples of :mod:`~itgm.compression.compress`.
	"""
	from itgm.compression.compress import _D, _U

	layout: PortLayout = scheme.ports
	pattern = scheme.pattern
	n, k = data.num_vertices, len(instances)
	edges: list = []
	bridges = 0

	def loop(part: Part, v: int, labels) -> _U | _D:
		labels = frozenset(labels)
		if part is Part.UNDIRECTED:
			return _U(frozenset({v}), labels)
		return _D(frozenset({v}), frozenset({v}), labels)

	for e in sorted(touched):
		edge = data.edges[e]
		if e in instance_edge:
			i, j = instance_edge[e]
			extra = edge.labels - pattern.edges[j].labels
			if extra:
				_, ref = layout.pattern_edge_index[j]
				edges.append(loop(edge.part, n + i, extra | {ref}))
			continue
		own = scheme.view_edge_labels(edge.part, edge.labels)
		if isinstance(edge, UndirectedEdge):
			outside, groups = _group(edge.vertices, inst, port)
			if _ambiguous(groups):
				b = n + k + bridges
				bridges += 1
				edges.append(_U(frozenset(outside | {b}), own))
				for i, ports in sorted(groups.items()):
					labels = {layout.port(Part.UNDIRECTED, x) for x in ports}
					edges.append(_U(frozenset({b, n + i}), frozenset(labels)))
				continue
			ports = next(iter(groups.values()))
			labels = own | {layout.port(Part.UNDIRECTED, x) for x in ports}
			edges.append(_U(frozenset(outside | {n + i for i in groups}), labels))
			continue
		tail_out, tail_groups = _group(edge.tail, inst, port)
		head_out, head_groups = _group(edge.head, inst, port)
		if _ambiguous(tail_groups) or _ambiguous(head_groups):
			b = n + k + bridges
			bridges += 1
			tail = tail_out | ({b} if tail_groups else set())
			head = head_out | ({b} if head_groups else set())
			edges.append(_D(frozenset(tail), frozenset(head), own))
			for i in sorted(set(tail_groups) | set(head_groups)):
				labels = {
					layout.port(Part.DIRECTED, x) for x in tail_groups.get(i, ())
				} | {
					layout.port(Part.DIRECTED, x, head=True)
					for x in head_groups.get(i, ())
				}
				edges.append(_D(frozenset({b}), frozenset({n + i}), frozenset(labels)))
			continue
		labels = set(own)
		if tail_groups:
			ports = next(iter(tail_groups.values()))
			labels |= {layout.port(Part.DIRECTED, x) for x in ports}
		if head_groups:
			ports = next(iter(head_groups.values()))
			labels |= {layout.port(Part.DIRECTED, x, head=True) for x in ports}
		edges.append(
			_D(
				frozenset(tail_out | {n + i for i in tail_groups}),
				frozenset(head_out | {n + i for i in head_groups}),
				frozenset(labels),
			)
		)

	if layout.copies is not None:
		host, base = layout.copies
		for i, instance in enumerate(instances):
			for x, v in enumerate(instance.vertices):
				extra = data.vertex_labels[v] - pattern.vertex_labels[x]
				if extra:
					labels = {base + label for label in extra}
					labels.add(layout.port(host, x))
					edges.append(loop(host, n + i, labels))
	return edges, bridges


# -- decompressing ---------------------------------------------------------------------


class _Labels:
	"""Sorts one part's labels into the blocks of the layout."""

	def __init__(self, layout: PortLayout, p: int, part: Part) -> None:
		self.base = layout.edge_base.get(part, 0)
		self.port = layout.ports.get(part)
		self.head = layout.head_ports if part is Part.DIRECTED else None
		self.p = p
		self.refs = {
			label: k for k, (q, label) in layout.pattern_edge_index.items() if q is part
		}
		copies = layout.copies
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


def decompress_ports(graph: Graph, scheme) -> Graph:
	"""Rebuild the data graph from a graph compressed with port labels.

	The vertices are numbered as in
	:func:`~itgm.compression.decompress.decompress`.
	"""
	layout: PortLayout = scheme.ports
	for part in Part:
		if graph.alphabets.size(part) > layout.alphabets.size(part):
			raise CompressionError(
				f"the {part.value} alphabet of the compressed graph is too large"
			)
	pattern = scheme.pattern
	p = pattern.num_vertices
	lam = frozenset({scheme.lam})
	bridge = frozenset({layout.bridge})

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
		elif scheme.lam in labels or layout.bridge in labels:
			raise CompressionError(f"vertex {v} mixes Λ or β with other labels")
		else:
			kind.append("o")
			outside.append(v)
	m = len(outside)
	new_outside = {v: r for r, v in enumerate(outside)}
	block = {v: m + r * p for r, v in enumerate(lams)}

	vertex_labels = [
		set(scheme.unview_vertex_labels(graph.vertex_labels[v])) for v in outside
	]
	for _ in lams:
		vertex_labels.extend(set(s) for s in pattern.vertex_labels)

	# The pattern's edges, once per instance; extra labels are added later.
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

	sorters = {
		part: _Labels(layout, p, part) for part in (Part.UNDIRECTED, Part.DIRECTED)
	}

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
				raise CompressionError(f"{e!r} is not an extra-labels loop")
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

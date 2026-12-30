"""Finding the extra parts at the instances of a pattern.

An **extra edge** is a data edge that touches an instance of the norm and is not in any
instance. It may bring new vertices. The instance with the edge is an **extension** of
the norm, as in GBAD-P.

An edge can touch several instances, and so extend the norm in several ways. It is
reported once, in the way that most extra edges have: the most normal explanation.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple

from itgad.near import graph_key
from itgm.codes.canonical import canonical_graph
from itgm.compression.instances import Instance
from itgm.graphs.edges import (
	BOTH,
	HEAD,
	TAIL,
	DirectedEdge,
	UndirectedEdge,
	edge_ends,
)
from itgm.graphs.graph import Graph


class Attachment(NamedTuple):
	"""How an extra edge is attached to the norm."""

	directed: bool
	inside: tuple[tuple[int, int], ...]
	"""``(vertex of the norm, role)`` for each of its vertices that is in the instance,
	sorted. The roles are those of :func:`itgm.graphs.edges.edge_ends`."""
	outside: tuple[tuple[int, tuple[int, ...]], ...]
	"""``(role, labels)`` for each new vertex, sorted."""
	labels: tuple[int, ...]
	"""The edge's labels, sorted."""


class ExtraEdge(NamedTuple):
	"""An extra edge and the instance that it is attached to."""

	vertices: tuple[int, ...]
	"""The data vertex for each of the norm's."""
	edges: tuple[int, ...]
	"""The data edge for each of the norm's."""
	extra: int
	"""The extra data edge."""
	frequency: int
	"""How many extra edges can be attached in a way that looks the same, itself
	included: the norm with the edge is isomorphic."""


def attachment_of(data: Graph, vertices: Sequence[int], extra: int) -> Attachment:
	"""How the data edge ``extra`` is attached to the instance on ``vertices``."""
	place = {v: x for x, v in enumerate(vertices)}
	edge = data.edges[extra]
	inside, outside = [], []
	for v, role in edge_ends(edge):
		if v in place:
			inside.append((place[v], role))
		else:
			outside.append((role, tuple(sorted(data.vertex_labels[v]))))
	return Attachment(
		isinstance(edge, DirectedEdge),
		tuple(sorted(inside)),
		tuple(sorted(outside)),
		tuple(sorted(edge.labels)),
	)


def extended(norm: Graph, data: Graph, a: Attachment) -> Graph:
	"""The norm with the extra edge, and the new vertices after its own."""
	n = norm.num_vertices
	ends = [*a.inside, *((n + i, role) for i, (role, _) in enumerate(a.outside))]
	edge: UndirectedEdge | DirectedEdge
	if a.directed:
		edge = DirectedEdge(
			[x for x, role in ends if role in (TAIL, BOTH)],
			[x for x, role in ends if role in (HEAD, BOTH)],
			a.labels,
		)
	else:
		edge = UndirectedEdge([x for x, _ in ends], a.labels)
	labels = [*norm.vertex_labels, *(labels for _, labels in a.outside)]
	return Graph(len(labels), [*norm.edges, edge], labels, data.alphabets)


def extra_edges(
	data: Graph, norm: Graph, found: Sequence[Instance], overlap: bool
) -> list[ExtraEdge]:
	"""The extra edges at the instances ``found`` of ``norm`` (every one in the data),
	each once, sorted by instance and edge.

	With ``overlap``, an edge that is in an instance is still extra to the others.
	"""
	normal = set() if overlap else {e for x in found for e in x.edges}
	keys: list[tuple] = []
	shapes: dict[tuple, int] = {}
	shape_of: dict[Attachment, int] = {}
	ways: dict[int, dict[int, tuple[tuple[int, ...], tuple[int, ...]]]] = {}
	"""For each extra edge, its shapes and the first instance that gives each."""
	for x in found:
		own = set(x.edges)
		at = (tuple(x.vertices), tuple(x.edges))
		for e in {e for v in x.vertices for e in data.incident_edges(v)}:
			if e in own or e in normal:
				continue
			a = attachment_of(data, x.vertices, e)
			shape = shape_of.get(a)
			if shape is None:
				key = graph_key(canonical_graph(extended(norm, data, a)))
				shape = shapes.setdefault(key, len(shapes))
				if shape == len(keys):
					keys.append(key)
				shape_of[a] = shape
			of_edge = ways.setdefault(e, {})
			if shape not in of_edge or at < of_edge[shape]:
				of_edge[shape] = at
	count = Counter(shape for of_edge in ways.values() for shape in of_edge)
	out = []
	for e, of_edge in ways.items():
		shape = min(of_edge, key=lambda s: (-count[s], keys[s]))
		out.append(ExtraEdge(*of_edge[shape], e, count[shape]))
	return sorted(out)

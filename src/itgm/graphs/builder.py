"""A mutable workspace for building or changing a :class:`~itgm.graphs.graph.Graph`."""

from __future__ import annotations

from itgm.errors import GraphError
from itgm.graphs.edges import (
	DirectedEdge,
	Edge,
	LabelSpec,
	UndirectedEdge,
	VertexSpec,
	_int_set,
	_is_int,
)
from itgm.graphs.graph import Graph
from itgm.graphs.labels import Alphabets


class GraphBuilder:
	"""A mutable workspace for building or changing a :class:`Graph`.

	Changes happen in place; :meth:`build` makes one immutable copy at the end.
	"""

	def __init__(self, alphabets: Alphabets | None = None) -> None:
		self._alphabets: Alphabets | None = None
		self.alphabets = alphabets
		self._vertex_labels: list[frozenset[int]] = []
		self._edges: list[Edge] = []

	@classmethod
	def from_graph(cls, g: Graph) -> GraphBuilder:
		"""Start from a copy of ``g``, keeping its alphabets.

		Set :attr:`alphabets` to ``None`` (or larger sizes) before adding labels
		outside them.
		"""
		b = cls(g.alphabets)
		b._vertex_labels = list(g.vertex_labels)
		b._edges = list(g.edges)
		return b

	@property
	def alphabets(self) -> Alphabets | None:
		"""The alphabets :meth:`build` uses; ``None`` infers them from the labels."""
		return self._alphabets

	@alphabets.setter
	def alphabets(self, value: Alphabets | None) -> None:
		if value is not None and not isinstance(value, Alphabets):
			raise GraphError(f"alphabets must be an Alphabets or None, got {value!r}")
		self._alphabets = value

	@property
	def num_vertices(self) -> int:
		return len(self._vertex_labels)

	@property
	def num_edges(self) -> int:
		return len(self._edges)

	def _check_vertices(self, vertices: frozenset[int]) -> None:
		bad = [v for v in vertices if v >= len(self._vertex_labels)]
		if bad:
			raise GraphError(
				f"vertex {min(bad)} does not exist; "
				f"there are {len(self._vertex_labels)} vertices"
			)

	def _check_edge(self, e: int) -> None:
		if not _is_int(e) or not 0 <= e < len(self._edges):
			raise GraphError(f"no edge {e!r}; there are {len(self._edges)} edges")

	def add_vertex(self, labels: LabelSpec = None) -> int:
		"""Add a vertex and return its index."""
		self._vertex_labels.append(_int_set(labels, "vertex labels"))
		return len(self._vertex_labels) - 1

	def add_vertices(self, count: int, labels: LabelSpec = None) -> range:
		"""Add ``count`` vertices, all with the same labels; return their indices."""
		if not _is_int(count) or count < 0:
			raise GraphError(f"count must be an int >= 0, got {count!r}")
		start = len(self._vertex_labels)
		self._vertex_labels.extend([_int_set(labels, "vertex labels")] * count)
		return range(start, start + count)

	def add_edge(self, vertices: VertexSpec, labels: LabelSpec = None) -> int:
		"""Add an undirected edge on ``vertices`` and return its index."""
		e = UndirectedEdge(vertices, labels)
		self._check_vertices(e.vertices)
		self._edges.append(e)
		return len(self._edges) - 1

	def add_arc(
		self, tail: VertexSpec, head: VertexSpec, labels: LabelSpec = None
	) -> int:
		"""Add a directed edge from ``tail`` to ``head`` and return its index."""
		e = DirectedEdge(tail, head, labels)
		self._check_vertices(e.all_vertices())
		self._edges.append(e)
		return len(self._edges) - 1

	def set_vertex_labels(self, v: int, labels: LabelSpec) -> None:
		"""Replace the labels of vertex ``v``."""
		if not _is_int(v) or not 0 <= v < len(self._vertex_labels):
			raise GraphError(f"no vertex {v!r}")
		self._vertex_labels[v] = _int_set(labels, "vertex labels")

	def set_edge_labels(self, e: int, labels: LabelSpec) -> None:
		"""Replace the labels of edge ``e``."""
		self._check_edge(e)
		old = self._edges[e]
		if isinstance(old, UndirectedEdge):
			self._edges[e] = UndirectedEdge(old.vertices, labels)
		else:
			self._edges[e] = DirectedEdge(old.tail, old.head, labels)

	def remove_edge(self, e: int) -> None:
		"""Remove edge ``e``; later edges move down by one index."""
		self._check_edge(e)
		del self._edges[e]

	def build(self) -> Graph:
		"""Return the graph built so far, validated."""
		return Graph(
			len(self._vertex_labels), self._edges, self._vertex_labels, self._alphabets
		)

"""Edges of the general graph.

An :class:`UndirectedEdge` joins a non-empty set of vertices. A
:class:`DirectedEdge` goes from a non-empty tail set to a non-empty head set;
the two sets may overlap. Both carry a (possibly empty) set of integer labels.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from itgm.errors import GraphError
from itgm.graphs.labels import Part

LabelSpec = int | Iterable[int] | None
"""Labels as accepted from callers: ``None`` (no labels), one int, or ints."""

VertexSpec = int | Iterable[int]
"""Vertices as accepted from callers: one int, or ints."""


def _is_int(value: object) -> bool:
	return isinstance(value, int) and not isinstance(value, bool)


def _int_set(spec: VertexSpec | LabelSpec, what: str) -> frozenset[int]:
	"""Normalize ``spec`` to a frozenset of non-negative ints."""
	if spec is None:
		return frozenset()
	if _is_int(spec):
		items: Iterable[object] = (spec,)
	elif isinstance(spec, (str, bytes)):
		raise GraphError(f"{what} must be ints, got {spec!r}")
	else:
		try:
			items = tuple(spec)  # type: ignore[arg-type]
		except TypeError:
			raise GraphError(f"{what} must be an int or ints, got {spec!r}") from None
	for item in items:
		if not _is_int(item) or item < 0:  # type: ignore[operator]
			raise GraphError(f"{what} must be ints >= 0, got {item!r}")
	return frozenset(items)  # type: ignore[arg-type]


def _vertex_set(spec: VertexSpec, what: str) -> frozenset[int]:
	vertices = _int_set(spec, what)
	if not vertices:
		raise GraphError(f"{what} must not be empty")
	return vertices


@dataclass(frozen=True, slots=True, init=False)
class UndirectedEdge:
	"""An undirected (hyper)edge on a non-empty set of vertices."""

	vertices: frozenset[int]
	labels: frozenset[int]

	def __init__(self, vertices: VertexSpec, labels: LabelSpec = None) -> None:
		object.__setattr__(self, "vertices", _vertex_set(vertices, "edge vertices"))
		object.__setattr__(self, "labels", _int_set(labels, "edge labels"))

	@property
	def part(self) -> Part:
		return Part.UNDIRECTED

	@property
	def is_loop(self) -> bool:
		"""Whether the edge has a single vertex."""
		return len(self.vertices) == 1

	@property
	def is_hyper(self) -> bool:
		"""Whether the edge has more than two vertices."""
		return len(self.vertices) > 2

	def all_vertices(self) -> frozenset[int]:
		return self.vertices

	def endpoint_key(self) -> tuple:
		"""A sortable key of the edge's kind and vertex sets, ignoring labels."""
		return (0, tuple(sorted(self.vertices)), ())

	def sort_key(self) -> tuple:
		"""A sortable key of the whole edge, labels included."""
		return (*self.endpoint_key(), tuple(sorted(self.labels)))

	def __repr__(self) -> str:
		labels = f", labels={set(sorted(self.labels))}" if self.labels else ""
		return f"UndirectedEdge({set(sorted(self.vertices))}{labels})"


@dataclass(frozen=True, slots=True, init=False)
class DirectedEdge:
	"""A directed (hyper)edge from a non-empty tail set to a non-empty head set."""

	tail: frozenset[int]
	head: frozenset[int]
	labels: frozenset[int]

	def __init__(
		self, tail: VertexSpec, head: VertexSpec, labels: LabelSpec = None
	) -> None:
		object.__setattr__(self, "tail", _vertex_set(tail, "edge tail"))
		object.__setattr__(self, "head", _vertex_set(head, "edge head"))
		object.__setattr__(self, "labels", _int_set(labels, "edge labels"))

	@property
	def part(self) -> Part:
		return Part.DIRECTED

	@property
	def is_loop(self) -> bool:
		"""Whether the tail and head sets intersect."""
		return not self.tail.isdisjoint(self.head)

	@property
	def is_hyper(self) -> bool:
		"""Whether the tail or the head has more than one vertex."""
		return len(self.tail) > 1 or len(self.head) > 1

	def all_vertices(self) -> frozenset[int]:
		return self.tail | self.head

	def endpoint_key(self) -> tuple:
		"""A sortable key of the edge's kind and vertex sets, ignoring labels."""
		return (1, tuple(sorted(self.tail)), tuple(sorted(self.head)))

	def sort_key(self) -> tuple:
		"""A sortable key of the whole edge, labels included."""
		return (*self.endpoint_key(), tuple(sorted(self.labels)))

	def __repr__(self) -> str:
		labels = f", labels={set(sorted(self.labels))}" if self.labels else ""
		tail, head = set(sorted(self.tail)), set(sorted(self.head))
		return f"DirectedEdge({tail}, {head}{labels})"


Edge = UndirectedEdge | DirectedEdge


# What a vertex is to an edge.
MEMBER, TAIL, HEAD, BOTH = 0, 1, 2, 3

Ends = tuple[tuple[int, int], ...]
"""An edge's ``(vertex, role)`` pairs, sorted."""


def edge_ends(edge: Edge) -> Ends:
	"""The vertices of ``edge`` with their roles."""
	if isinstance(edge, UndirectedEdge):
		return tuple((v, MEMBER) for v in sorted(edge.vertices))
	return tuple(
		(v, (BOTH if v in edge.tail else HEAD) if v in edge.head else TAIL)
		for v in sorted(edge.all_vertices())
	)

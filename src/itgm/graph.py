"""The general graph: a multi-labeled mixed multi-hypergraph.

* Vertices are ``0 .. n-1`` with ``n >= 1``.
* An :class:`UndirectedEdge` joins a non-empty set of vertices. A
  :class:`DirectedEdge` goes from a non-empty tail set to a non-empty head set;
  the two sets may overlap.
* Edges are kept in insertion order and referred to by index, which is how
  parallel edges are told apart.
* Every vertex and edge has a (possibly empty) set of integer labels. Within one
  part (vertices, undirected edges, directed edges) every element is unlabeled,
  or every element is labeled.

A :class:`Graph` is immutable and hashable. Use :class:`GraphBuilder` to build
or change one.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from functools import cached_property

from itgm.errors import GraphError, GraphTypeError
from itgm.graph_type import Directedness, GraphType, Labeling
from itgm.labels import Alphabets, Part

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


class Graph:
	"""An immutable multi-labeled mixed multi-hypergraph.

	Two graphs are equal when they have the same number of vertices, the same
	vertex labels, the same multiset of edges (with labels, in any order) and the
	same alphabets. Isomorphic graphs with different vertex numberings are not
	equal.
	"""

	def __init__(
		self,
		num_vertices: int,
		edges: Iterable[Edge] = (),
		vertex_labels: Sequence[LabelSpec] | None = None,
		alphabets: Alphabets | None = None,
	) -> None:
		if not _is_int(num_vertices) or num_vertices < 1:
			raise GraphError(f"a graph needs at least one vertex, got {num_vertices!r}")
		n = num_vertices

		if vertex_labels is None:
			vlabels = (frozenset(),) * n
		else:
			vlabels = tuple(_int_set(s, "vertex labels") for s in vertex_labels)
			if len(vlabels) != n:
				raise GraphError(
					f"got labels for {len(vlabels)} vertices, expected {n}"
				)

		edge_tuple = tuple(edges)
		for i, e in enumerate(edge_tuple):
			if not isinstance(e, (UndirectedEdge, DirectedEdge)):
				raise GraphError(
					f"edge {i} is not an UndirectedEdge or DirectedEdge: {e!r}"
				)
			bad = [v for v in e.all_vertices() if v >= n]
			if bad:
				raise GraphError(f"edge {i} uses vertex {min(bad)}, but n = {n}")

		self._n = n
		self._vertex_labels = vlabels
		self._edges = edge_tuple

		used = {}
		for part in Part:
			label_sets = self._label_sets(part)
			try:
				Labeling.of_sizes([len(s) for s in label_sets])
			except GraphError:
				raise GraphError(
					f"{part.value} labels: some elements are labeled and others are not"
				) from None
			used[part] = max((max(s) + 1 for s in label_sets if s), default=0)

		if alphabets is None:
			alphabets = Alphabets(*(used[p] for p in Part))
		elif not isinstance(alphabets, Alphabets):
			raise GraphError(f"alphabets must be an Alphabets, got {alphabets!r}")
		else:
			for part in Part:
				if used[part] > alphabets.size(part):
					raise GraphError(
						f"{part.value} label {used[part] - 1} is outside the alphabet "
						f"of size {alphabets.size(part)}"
					)
		self._alphabets = alphabets

	# -- basic accessors --------------------------------------------------------

	@property
	def num_vertices(self) -> int:
		return self._n

	@property
	def vertex_labels(self) -> tuple[frozenset[int], ...]:
		return self._vertex_labels

	@property
	def edges(self) -> tuple[Edge, ...]:
		return self._edges

	@property
	def alphabets(self) -> Alphabets:
		return self._alphabets

	def num_edges(self) -> int:
		return len(self._edges)

	@cached_property
	def _undirected(self) -> tuple[int, ...]:
		return tuple(
			i for i, e in enumerate(self._edges) if isinstance(e, UndirectedEdge)
		)

	@cached_property
	def _directed(self) -> tuple[int, ...]:
		return tuple(
			i for i, e in enumerate(self._edges) if isinstance(e, DirectedEdge)
		)

	def undirected_edges(self) -> tuple[int, ...]:
		"""Indices of the undirected edges, in order."""
		return self._undirected

	def directed_edges(self) -> tuple[int, ...]:
		"""Indices of the directed edges, in order."""
		return self._directed

	@cached_property
	def _incidence(self) -> tuple[tuple[int, ...], ...]:
		lists: list[list[int]] = [[] for _ in range(self._n)]
		for i, e in enumerate(self._edges):
			for v in e.all_vertices():
				lists[v].append(i)
		return tuple(tuple(x) for x in lists)

	def incident_edges(self, v: int) -> tuple[int, ...]:
		"""Indices of the edges that contain vertex ``v`` (in a tail, head or set)."""
		if not _is_int(v) or not 0 <= v < self._n:
			raise GraphError(f"no vertex {v!r} in a graph with {self._n} vertices")
		return self._incidence[v]

	def _label_sets(self, part: Part) -> list[frozenset[int]]:
		if part is Part.VERTEX:
			return list(self._vertex_labels)
		cls = UndirectedEdge if part is Part.UNDIRECTED else DirectedEdge
		return [e.labels for e in self._edges if isinstance(e, cls)]

	# -- equality ---------------------------------------------------------------

	@cached_property
	def _edge_multiset(self) -> tuple[tuple, ...]:
		return tuple(sorted(e.sort_key() for e in self._edges))

	def __eq__(self, other: object) -> bool:
		if not isinstance(other, Graph):
			return NotImplemented
		if self is other:
			return True
		return (
			self._n == other._n
			and len(self._edges) == len(other._edges)
			and self._alphabets == other._alphabets
			and self._vertex_labels == other._vertex_labels
			and self._edge_multiset == other._edge_multiset
		)

	@cached_property
	def _hash(self) -> int:
		return hash(
			(self._n, self._alphabets, self._vertex_labels, self._edge_multiset)
		)

	def __hash__(self) -> int:
		return self._hash

	def __repr__(self) -> str:
		parts = [f"num_vertices={self._n}"]
		if self._edges:
			parts.append(f"edges={list(self._edges)!r}")
		if any(self._vertex_labels):
			labels = [set(sorted(s)) for s in self._vertex_labels]
			parts.append(f"vertex_labels={labels!r}")
		return f"Graph({', '.join(parts)})"

	# -- graph types ------------------------------------------------------------

	@cached_property
	def _minimal_type(self) -> GraphType:
		has_u = bool(self._undirected)
		has_d = bool(self._directed)
		if has_u and has_d:
			directedness = Directedness.MIXED
		elif has_d:
			directedness = Directedness.DIRECTED
		else:
			directedness = Directedness.UNDIRECTED
		keys = [e.endpoint_key() for e in self._edges]
		return GraphType(
			directedness=directedness,
			hyper=any(e.is_hyper for e in self._edges),
			multi=len(set(keys)) < len(keys),
			loops=any(e.is_loop for e in self._edges),
			vertex_labeling=self._labeling(Part.VERTEX),
			undirected_labeling=self._labeling(Part.UNDIRECTED),
			directed_labeling=self._labeling(Part.DIRECTED),
		)

	def _labeling(self, part: Part) -> Labeling:
		return Labeling.of_sizes([len(s) for s in self._label_sets(part)])

	def minimal_type(self) -> GraphType:
		"""The most restrictive :class:`GraphType` this graph satisfies.

		A graph with no edges satisfies every directedness; it reports
		``UNDIRECTED``.
		"""
		return self._minimal_type

	def can_view_as(self, t: GraphType) -> bool:
		"""Whether :meth:`as_type` can convert this graph to type ``t``.

		This is ``minimal_type() <= t``, except that a graph with no edges can be
		viewed with any directedness.
		"""
		m = self._minimal_type
		if not self._edges:
			m = replace(m, directedness=t.directedness)
		return m <= t

	def is_of_type(self, t: GraphType) -> bool:
		"""Whether this graph satisfies every flag of ``t`` as it stands."""
		try:
			self.validate(t)
		except GraphTypeError:
			return False
		return True

	def validate(self, t: GraphType) -> None:
		"""Raise :class:`GraphTypeError` naming the first element that breaks ``t``."""
		labeling = t.vertex_labeling
		for v, labels in enumerate(self._vertex_labels):
			if not labeling.fits(len(labels)):
				raise GraphTypeError(
					f"vertex {v} has {len(labels)} labels; "
					f"vertex labeling is {labeling.name}"
				)
		seen: dict[tuple, int] = {}
		for i, e in enumerate(self._edges):
			directed = isinstance(e, DirectedEdge)
			if directed and t.directedness is Directedness.UNDIRECTED:
				raise GraphTypeError(f"edge {i} is directed in an undirected type")
			if not directed and t.directedness is Directedness.DIRECTED:
				raise GraphTypeError(f"edge {i} is undirected in a directed type")
			if e.is_hyper and not t.hyper:
				raise GraphTypeError(f"edge {i} is a hyperedge: {e!r}")
			if e.is_loop and not t.loops:
				raise GraphTypeError(f"edge {i} is a loop: {e!r}")
			labeling = t.labeling(e.part)
			if not labeling.fits(len(e.labels)):
				raise GraphTypeError(
					f"edge {i} has {len(e.labels)} labels; "
					f"{e.part.value} edge labeling is {labeling.name}"
				)
			if not t.multi:
				key = e.endpoint_key()
				if key in seen:
					raise GraphTypeError(f"edges {seen[key]} and {i} are parallel")
				seen[key] = i

	def as_type(self, t: GraphType) -> Graph:
		"""Return this graph viewed as type ``t``.

		Only labels change: a part that is unlabeled but must be labeled under
		``t`` gets the label 0 on every element, in an alphabet of size at least 1.
		Raises :class:`GraphTypeError` if ``t`` is not at least the minimal type.
		"""
		if not self.can_view_as(t):
			raise GraphTypeError(
				f"cannot view a graph of type {self._minimal_type} as {t}"
			)
		need = [
			p
			for p in Part
			if self._labeling(p) is Labeling.NONE
			and t.labeling(p) is not Labeling.NONE
			and self._label_sets(p)
		]
		if not need:
			return self
		zero = frozenset({0})
		vlabels = self._vertex_labels
		if Part.VERTEX in need:
			vlabels = (zero,) * self._n
		edges = []
		for e in self._edges:
			if e.part in need:
				if isinstance(e, UndirectedEdge):
					e = UndirectedEdge(e.vertices, zero)
				else:
					e = DirectedEdge(e.tail, e.head, zero)
			edges.append(e)
		sizes = {
			p.value: max(1, self._alphabets.size(p))
			if p in need
			else self._alphabets.size(p)
			for p in Part
		}
		return Graph(self._n, edges, vlabels, Alphabets(**sizes))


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

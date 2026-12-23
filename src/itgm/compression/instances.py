"""Instances of a pattern in a graph, and the checks compression needs.

An :class:`Instance` says where one copy of the pattern ``H`` sits in the data
graph ``D``: ``vertices[x]`` is the vertex of ``D`` that plays pattern vertex
``x``, and ``edges[k]`` is the index of the edge of ``D`` that plays pattern
edge ``k``. The instances used for one compression must not overlap: no vertex
of ``D`` (and so no edge) is in two of them. Edges between instances are fine.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from itgm.errors import CompressionError, GraphTypeError
from itgm.graphs.edges import DirectedEdge, UndirectedEdge, _is_int
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType, Labeling
from itgm.graphs.labels import Part


def _int_tuple(values: Iterable[int], what: str) -> tuple[int, ...]:
	try:
		items = tuple(values)
	except TypeError:
		raise CompressionError(f"{what} must be ints, got {values!r}") from None
	for item in items:
		if not _is_int(item) or item < 0:
			raise CompressionError(f"{what} must be ints >= 0, got {item!r}")
	return items


@dataclass(frozen=True, slots=True, init=False)
class Instance:
	"""One copy of a pattern in a graph.

	``vertices[x]`` is the data vertex for pattern vertex ``x``; ``edges[k]`` is
	the index of the data edge for pattern edge ``k``.
	"""

	vertices: tuple[int, ...]
	edges: tuple[int, ...]

	def __init__(self, vertices: Iterable[int], edges: Iterable[int] = ()) -> None:
		object.__setattr__(self, "vertices", _int_tuple(vertices, "instance vertices"))
		object.__setattr__(self, "edges", _int_tuple(edges, "instance edges"))

	@classmethod
	def _of(cls, vertices: tuple[int, ...], edges: tuple[int, ...]) -> Instance:
		"""An instance of tuples known to hold ints >= 0, without checking them."""
		self = object.__new__(cls)
		object.__setattr__(self, "vertices", vertices)
		object.__setattr__(self, "edges", edges)
		return self

	def __repr__(self) -> str:
		return f"Instance(vertices={list(self.vertices)}, edges={list(self.edges)})"


def _labels_fit(data: frozenset[int], pattern: frozenset[int], labeling: Labeling):
	"""Whether a data element's labels match a pattern element's labels.

	A multi-labeled data element may carry more labels than the pattern element;
	otherwise the labels must be the same.
	"""
	if labeling is Labeling.MULTI:
		return pattern <= data
	return pattern == data


def check_pattern(pattern: Graph, data: Graph, data_type: GraphType) -> None:
	"""Raise :class:`CompressionError` unless ``pattern`` fits ``data``'s type.

	The pattern must be a graph of ``data_type`` whose labels lie in ``data``'s
	alphabets, since it is sent with the same code as the data.
	"""
	if not isinstance(pattern, Graph):
		raise CompressionError(f"the pattern must be a Graph, got {pattern!r}")
	try:
		pattern.validate(data_type)
	except GraphTypeError as exc:
		raise CompressionError(
			f"the pattern does not fit the data type: {exc}"
		) from None
	for part in Part:
		if pattern.alphabets.size(part) > data.alphabets.size(part):
			used = pattern.alphabets.size(part)
			raise CompressionError(
				f"the pattern's {part.value} alphabet has {used} labels, but the "
				f"data's has {data.alphabets.size(part)}"
			)


def _check_sizes(i: int, inst: Instance, pattern: Graph) -> None:
	if not isinstance(inst, Instance):
		raise CompressionError(f"instance {i} is not an Instance: {inst!r}")
	if len(inst.vertices) != pattern.num_vertices:
		raise CompressionError(
			f"instance {i} maps {len(inst.vertices)} vertices, "
			f"but the pattern has {pattern.num_vertices}"
		)
	if len(inst.edges) != pattern.num_edges():
		raise CompressionError(
			f"instance {i} maps {len(inst.edges)} edges, "
			f"but the pattern has {pattern.num_edges()}"
		)


def check_shapes(data: Graph, pattern: Graph, instances: Sequence[Instance]) -> None:
	"""The part of :func:`check_instances` that keeps numbers in range.

	Raise :class:`CompressionError` unless every instance has as many vertices and
	edges as the pattern, all of them in ``data``. The functions with a ``check``
	argument do this even with ``check=False``.
	"""
	if not isinstance(pattern, Graph):
		raise CompressionError(f"the pattern must be a Graph, got {pattern!r}")
	n, m = data.num_vertices, data.num_edges()
	for i, inst in enumerate(instances):
		_check_sizes(i, inst, pattern)
		for v in inst.vertices:
			if v >= n:
				raise CompressionError(f"instance {i}: no vertex {v} in the data")
		for e in inst.edges:
			if e >= m:
				raise CompressionError(f"instance {i}: no edge {e} in the data")


def check_instances(
	data: Graph,
	pattern: Graph,
	instances: Sequence[Instance],
	data_type: GraphType,
) -> None:
	"""Raise :class:`CompressionError` unless every instance is a valid, disjoint
	copy of ``pattern`` in ``data``.

	Each pattern vertex and edge must map to a data vertex and edge with the
	same labels (a superset, for a multi-labeled part), each pattern edge must
	map onto a data edge of the same kind with exactly the mapped vertices, and
	no data vertex or edge may be used twice.
	"""
	n, m = data.num_vertices, data.num_edges()
	used_vertices: dict[int, int] = {}
	for i, inst in enumerate(instances):
		_check_sizes(i, inst, pattern)
		for x, v in enumerate(inst.vertices):
			if v >= n:
				raise CompressionError(f"instance {i}: no vertex {v} in the data")
			if v in used_vertices:
				j = used_vertices[v]
				where = f"instances {j} and {i}" if j != i else f"instance {i} twice"
				raise CompressionError(f"vertex {v} is used by {where}")
			used_vertices[v] = i
			if not _labels_fit(
				data.vertex_labels[v],
				pattern.vertex_labels[x],
				data_type.vertex_labeling,
			):
				raise CompressionError(
					f"instance {i}: vertex {v} does not match the labels of "
					f"pattern vertex {x}"
				)
		if len(set(inst.edges)) != len(inst.edges):
			raise CompressionError(f"instance {i} uses an edge twice")
		f = inst.vertices
		for k, e in enumerate(inst.edges):
			if e >= m:
				raise CompressionError(f"instance {i}: no edge {e} in the data")
			h, d = pattern.edges[k], data.edges[e]
			if isinstance(h, UndirectedEdge):
				same = isinstance(d, UndirectedEdge) and d.vertices == frozenset(
					f[x] for x in h.vertices
				)
			else:
				same = (
					isinstance(d, DirectedEdge)
					and d.tail == frozenset(f[x] for x in h.tail)
					and d.head == frozenset(f[x] for x in h.head)
				)
			if not same:
				raise CompressionError(
					f"instance {i}: edge {e} is not the image of pattern edge {k}"
				)
			if not _labels_fit(d.labels, h.labels, data_type.labeling(h.part)):
				raise CompressionError(
					f"instance {i}: edge {e} does not match the labels of "
					f"pattern edge {k}"
				)

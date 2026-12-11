"""The components that graph codes are assembled from.

A graph code is a sequence of components, chosen by the graph type's flags
(see :class:`~itgm.codes.graph_code.GraphCode`). Each component writes one part
of the codeword from a graph in canonical order, reads it back into a
:class:`DecodeState`, and gives its length from a :class:`GraphStats` alone.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.config import CodeConfig
from itgm.codes.integers import ceil_lg
from itgm.codes.matrix import matrix_decode, matrix_encode, matrix_length
from itgm.codes.subsets import (
	ceil_lg_binomial,
	lg_binomial,
	subset_decode,
	subset_encode,
)
from itgm.errors import CodeError, DecodeError
from itgm.graphs.edges import DirectedEdge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Labeling
from itgm.graphs.labels import Alphabets, Part


@dataclass(frozen=True)
class GraphStats:
	"""The counts that a graph's codeword length depends on.

	``label_sizes[part]`` lists ``(set size, how many elements)`` pairs, sorted.
	"""

	num_vertices: int
	num_undirected: int
	num_directed: int
	ones_plus: int
	ones_minus: int
	label_sizes: dict[Part, tuple[tuple[int, int], ...]] = field(compare=True)

	@classmethod
	def of(cls, g: Graph) -> GraphStats:
		ones_plus = ones_minus = 0
		sizes: dict[Part, Counter] = {p: Counter() for p in Part}
		for edge in g.edges:
			if isinstance(edge, UndirectedEdge):
				ones_plus += len(edge.vertices)
			else:
				ones_plus += len(edge.head)
				ones_minus += len(edge.tail)
			sizes[edge.part][len(edge.labels)] += 1
		for labels in g.vertex_labels:
			sizes[Part.VERTEX][len(labels)] += 1
		return cls(
			num_vertices=g.num_vertices,
			num_undirected=len(g.undirected_edges()),
			num_directed=len(g.directed_edges()),
			ones_plus=ones_plus,
			ones_minus=ones_minus,
			label_sizes={p: tuple(sorted(c.items())) for p, c in sizes.items()},
		)

	def count(self, part: Part) -> int:
		"""The number of elements in ``part``."""
		if part is Part.VERTEX:
			return self.num_vertices
		if part is Part.UNDIRECTED:
			return self.num_undirected
		return self.num_directed


@dataclass
class DecodeState:
	"""What has been read so far while decoding one codeword."""

	num_vertices: int = 0
	num_undirected: int = 0
	num_directed: int = 0
	plus: tuple[int, ...] = ()
	minus: tuple[int, ...] = ()
	labels: dict[Part, list[frozenset[int]]] = field(default_factory=dict)


class Component:
	"""One part of a graph codeword."""

	name: str

	def encode(self, writer: BitWriter, g: Graph, code: _Context) -> None:
		raise NotImplementedError

	def decode(self, reader: BitReader, state: DecodeState, code: _Context) -> None:
		raise NotImplementedError

	def length(
		self, stats: GraphStats, code: _Context, theoretical: bool
	) -> int | float:
		raise NotImplementedError


@dataclass(frozen=True)
class _Context:
	"""The agreed-on settings a component needs."""

	alphabets: Alphabets
	config: CodeConfig
	has_undirected: bool
	has_directed: bool


# -- counts -----------------------------------------------------------------------


class VertexCount(Component):
	"""``|V|``, in the configured integer code."""

	name = "vertex count"

	def encode(self, writer, g, code):
		code.config.integer_code.encode(writer, g.num_vertices)

	def decode(self, reader, state, code):
		state.num_vertices = code.config.integer_code.decode(reader)

	def length(self, stats, code, theoretical):
		return code.config.integer_code.length(stats.num_vertices)


class UndirectedCount(Component):
	"""``|E| + 1``, in the configured integer code."""

	name = "undirected edge count"

	def encode(self, writer, g, code):
		code.config.integer_code.encode(writer, len(g.undirected_edges()) + 1)

	def decode(self, reader, state, code):
		state.num_undirected = code.config.integer_code.decode(reader) - 1

	def length(self, stats, code, theoretical):
		return code.config.integer_code.length(stats.num_undirected + 1)


class DirectedCount(Component):
	"""``|A| + 1``, in the configured integer code."""

	name = "directed edge count"

	def encode(self, writer, g, code):
		code.config.integer_code.encode(writer, len(g.directed_edges()) + 1)

	def decode(self, reader, state, code):
		state.num_directed = code.config.integer_code.decode(reader) - 1

	def length(self, stats, code, theoretical):
		return code.config.integer_code.length(stats.num_directed + 1)


# -- incidence matrices -----------------------------------------------------------


class PlusMatrix(Component):
	"""``Gamma_{|V|, |E|+|A|}(I+)``: undirected vertex sets, then directed heads."""

	name = "I+"

	def encode(self, writer, g, code):
		cols = len(g.edges)
		positions = []
		for j, edge in enumerate(g.edges):
			members = edge.vertices if isinstance(edge, UndirectedEdge) else edge.head
			positions.extend(v * cols + j for v in members)
		matrix_encode(
			writer,
			positions,
			g.num_vertices,
			cols,
			code.config.count_code,
			code.config.integer_code,
		)

	def decode(self, reader, state, code):
		cols = state.num_undirected + state.num_directed
		state.plus = matrix_decode(
			reader,
			state.num_vertices,
			cols,
			code.config.count_code,
			code.config.integer_code,
		)

	def length(self, stats, code, theoretical):
		cols = stats.num_undirected + stats.num_directed
		return matrix_length(
			stats.num_vertices,
			cols,
			stats.ones_plus,
			code.config.count_code,
			theoretical,
			code.config.integer_code,
		)


class MinusMatrix(Component):
	"""``Gamma_{|V|, |A|}(I-)``: the tails of the directed edges."""

	name = "I-"

	def encode(self, writer, g, code):
		directed = [g.edges[e] for e in g.directed_edges()]
		cols = len(directed)
		positions = [v * cols + j for j, edge in enumerate(directed) for v in edge.tail]
		matrix_encode(
			writer,
			positions,
			g.num_vertices,
			cols,
			code.config.count_code,
			code.config.integer_code,
		)

	def decode(self, reader, state, code):
		state.minus = matrix_decode(
			reader,
			state.num_vertices,
			state.num_directed,
			code.config.count_code,
			code.config.integer_code,
		)

	def length(self, stats, code, theoretical):
		return matrix_length(
			stats.num_vertices,
			stats.num_directed,
			stats.ones_minus,
			code.config.count_code,
			theoretical,
			code.config.integer_code,
		)


# -- labels -----------------------------------------------------------------------


def _label_sets(g: Graph, part: Part) -> list[frozenset[int]]:
	if part is Part.VERTEX:
		return list(g.vertex_labels)
	kind = UndirectedEdge if part is Part.UNDIRECTED else DirectedEdge
	return [e.labels for e in g.edges if isinstance(e, kind)]


class SingleLabels(Component):
	"""One label per element, each in ``U_{|S|}`` (0 bits when ``|S| = 1``)."""

	def __init__(self, part: Part) -> None:
		self.part = part
		self.name = f"{part.value} labels"

	def encode(self, writer, g, code):
		size = code.alphabets.size(self.part)
		sets = _label_sets(g, self.part)
		if sets and size < 1:
			raise CodeError(f"the {self.part.value} alphabet is empty")
		for labels in sets:
			(label,) = labels
			if label >= size:
				raise CodeError(
					f"{self.part.value} label {label} is outside the alphabet of size "
					f"{size}"
				)
			writer.write(label, ceil_lg(size) if size else 0)

	def decode(self, reader, state, code):
		size = code.alphabets.size(self.part)
		count = _decoded_count(state, self.part)
		if count and size < 1:
			raise DecodeError(f"the {self.part.value} alphabet is empty")
		sets = []
		for _ in range(count):
			label = reader.read(ceil_lg(size))
			if label >= size:
				raise DecodeError(f"{self.part.value} label {label} is out of range")
			sets.append(frozenset({label}))
		state.labels[self.part] = sets

	def length(self, stats, code, theoretical):
		count = stats.count(self.part)
		if not count:
			return 0
		size = code.alphabets.size(self.part)
		if size < 1:
			raise CodeError(f"the {self.part.value} alphabet is empty")
		return count * (math.log2(size) if theoretical else ceil_lg(size))


class MultiLabels(Component):
	"""A non-empty label set per element.

	Sends ``m + 1`` in the integer code, with ``m = ceil(lg max |set|)``
	(``max`` is 1 for a part with no elements), then for each element ``|set| -
	1`` in ``m`` bits and the set in ``U_[S]^|set|``.
	"""

	def __init__(self, part: Part) -> None:
		self.part = part
		self.name = f"{part.value} labels"

	def encode(self, writer, g, code):
		size = code.alphabets.size(self.part)
		sets = _label_sets(g, self.part)
		m = ceil_lg(max((len(s) for s in sets), default=1))
		code.config.integer_code.encode(writer, m + 1)
		for labels in sets:
			if not labels:
				raise CodeError(f"a {self.part.value} label set is empty")
			if max(labels) >= size:
				raise CodeError(
					f"{self.part.value} label {max(labels)} is outside the alphabet "
					f"of size {size}"
				)
			writer.write(len(labels) - 1, m)
			subset_encode(writer, labels, size)

	def decode(self, reader, state, code):
		size = code.alphabets.size(self.part)
		m = code.config.integer_code.decode(reader) - 1
		sets = []
		for _ in range(_decoded_count(state, self.part)):
			k = reader.read(m) + 1
			if k > size:
				raise DecodeError(
					f"a set of {k} {self.part.value} labels does not fit an alphabet "
					f"of size {size}"
				)
			sets.append(frozenset(subset_decode(reader, size, k)))
		state.labels[self.part] = sets

	def length(self, stats, code, theoretical):
		size = code.alphabets.size(self.part)
		pairs = stats.label_sizes[self.part]
		largest = max((k for k, _ in pairs), default=1)
		if pairs and min(k for k, _ in pairs) < 1:
			raise CodeError(f"a {self.part.value} label set is empty")
		if pairs and largest > size:
			raise CodeError(
				f"a set of {largest} {self.part.value} labels does not fit an alphabet "
				f"of size {size}"
			)
		m = ceil_lg(largest)
		total: int | float = code.config.integer_code.length(m + 1)
		for k, count in pairs:
			rank = lg_binomial(size, k) if theoretical else ceil_lg_binomial(size, k)
			total += count * (m + rank)
		return total


def _decoded_count(state: DecodeState, part: Part) -> int:
	if part is Part.VERTEX:
		return state.num_vertices
	if part is Part.UNDIRECTED:
		return state.num_undirected
	return state.num_directed


def label_component(part: Part, labeling: Labeling) -> Component | None:
	"""The component for one part's labels, or ``None`` when it is unlabeled."""
	if labeling is Labeling.SINGLE:
		return SingleLabels(part)
	if labeling is Labeling.MULTI:
		return MultiLabels(part)
	return None

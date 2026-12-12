"""Incidence-matrix codes for every graph type, assembled from components.

A :class:`GraphCode` is fixed by a :class:`~itgm.graphs.graph_type.GraphType`,
the three alphabet sizes and a :class:`~itgm.codes.config.CodeConfig`, which the
sender and receiver agree on in advance. Its codeword is::

    |V| [|E|+1] [|A|+1] Gamma(I+) [Gamma(I-)] [labels...]

where the integers are written in the configured integer code (Elias delta by
default, gamma in the thesis) and the bracketed parts depend on the type's
directedness and labelings. The
hyper, multi and loops flags only restrict which graphs are valid.
"""

from __future__ import annotations

from dataclasses import dataclass

from itgm import _backend
from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.codes.canonical import canonical_graph
from itgm.codes.components import (
	Component,
	DecodeState,
	DirectedCount,
	GraphStats,
	MinusMatrix,
	PlusMatrix,
	UndirectedCount,
	VertexCount,
	_Context,
	label_component,
)
from itgm.codes.config import CodeConfig
from itgm.errors import CodeError, DecodeError, GraphError
from itgm.graphs.edges import DirectedEdge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, Part


def _parts_present(t: GraphType) -> tuple[bool, bool]:
	"""Whether the type has undirected and directed edges at all."""
	d = t.directedness
	return d is not Directedness.DIRECTED, d is not Directedness.UNDIRECTED


@dataclass(frozen=True)
class GraphCode:
	"""The code for one graph type, alphabet triple and configuration."""

	graph_type: GraphType
	alphabets: Alphabets
	config: CodeConfig = CodeConfig()

	def __post_init__(self) -> None:
		if not isinstance(self.graph_type, GraphType):
			raise CodeError(f"graph_type must be a GraphType, got {self.graph_type!r}")
		if not isinstance(self.alphabets, Alphabets):
			raise CodeError(f"alphabets must be an Alphabets, got {self.alphabets!r}")
		if not isinstance(self.config, CodeConfig):
			raise CodeError(f"config must be a CodeConfig, got {self.config!r}")

	@property
	def _context(self) -> _Context:
		has_u, has_d = _parts_present(self.graph_type)
		return _Context(self.alphabets, self.config, has_u, has_d)

	@property
	def components(self) -> tuple[Component, ...]:
		"""The components of this code, in codeword order."""
		t = self.graph_type
		has_u, has_d = _parts_present(t)
		comps: list[Component] = [VertexCount()]
		if has_u:
			comps.append(UndirectedCount())
		if has_d:
			comps.append(DirectedCount())
		comps.append(PlusMatrix())
		if has_d:
			comps.append(MinusMatrix())
		for part, present in (
			(Part.VERTEX, True),
			(Part.UNDIRECTED, has_u),
			(Part.DIRECTED, has_d),
		):
			comp = label_component(part, t.labeling(part)) if present else None
			if comp is not None:
				comps.append(comp)
		return tuple(comps)

	# -- checks -------------------------------------------------------------------

	def check(self, g: Graph) -> None:
		"""Raise if ``g`` cannot be encoded: it breaks the type or the alphabets."""
		if not isinstance(g, Graph):
			raise CodeError(f"expected a Graph, got {g!r}")
		g.validate(self.graph_type)
		for part in Part:
			if self.graph_type.labeling(part) is Labeling.NONE:
				continue
			size = self.alphabets.size(part)
			used = g.alphabets.size(part)
			if used > size:
				labels = [max(s) for s in _label_sets(g, part) if s and max(s) >= size]
				if labels:
					raise CodeError(
						f"{part.value} label {labels[0]} is outside the code's "
						f"alphabet of size {size}"
					)

	# -- encoding -----------------------------------------------------------------

	def parts(self, g: Graph) -> list[tuple[str, Bits]]:
		"""The codeword of ``g`` split into named pieces, in order."""
		self.check(g)
		return _backend.active().code_parts(self, g)

	def _parts(self, g: Graph) -> list[tuple[str, Bits]]:
		"""The pure-Python :meth:`parts`, for a checked ``g``."""
		c = canonical_graph(g, self.config.canonical_form)
		ctx = self._context
		out = []
		for comp in self.components:
			w = BitWriter()
			comp.encode(w, c, ctx)
			out.append((comp.name, w.bits()))
		return out

	def encode_to(self, writer: BitWriter, g: Graph) -> None:
		"""Append the codeword of ``g`` to ``writer``."""
		for _name, bits in self.parts(g):
			writer.write_bits(bits)

	def encode(self, g: Graph) -> Bits:
		"""The codeword of ``g``."""
		w = BitWriter()
		self.encode_to(w, g)
		return w.bits()

	# -- decoding -----------------------------------------------------------------

	def decode_from(self, reader: BitReader) -> Graph:
		"""Read one codeword from ``reader`` and return its graph."""
		return _backend.active().code_decode_from(self, reader)

	def _decode_from(self, reader: BitReader) -> Graph:
		"""The pure-Python :meth:`decode_from`."""
		state = DecodeState()
		ctx = self._context
		for comp in self.components:
			comp.decode(reader, state, ctx)
		return self._build(state)

	def decode(self, bits: Bits | str) -> Graph:
		"""Decode a whole codeword; leftover bits raise ``DecodeError``."""
		reader = BitReader(bits)
		g = self.decode_from(reader)
		if not reader.at_end():
			raise DecodeError(f"{reader.remaining()} bits left after the codeword")
		return g

	def _build(self, state: DecodeState) -> Graph:
		n = state.num_vertices
		nu, nd = state.num_undirected, state.num_directed
		cols = nu + nd
		plus: list[set[int]] = [set() for _ in range(cols)]
		for p in state.plus:
			plus[p % cols].add(p // cols)
		minus: list[set[int]] = [set() for _ in range(nd)]
		for p in state.minus:
			minus[p % nd].add(p // nd)
		edges = []
		for j in range(cols):
			if not plus[j]:
				raise DecodeError(f"column {j} of I+ is empty")
			labels = self._edge_labels(state, j, nu)
			if j < nu:
				edges.append(UndirectedEdge(plus[j], labels))
			else:
				tail = minus[j - nu]
				if not tail:
					raise DecodeError(f"column {j - nu} of I- is empty")
				edges.append(DirectedEdge(tail, plus[j], labels))
		vlabels = state.labels.get(Part.VERTEX)
		try:
			g = Graph(n, edges, vlabels, self.alphabets)
			g.validate(self.graph_type)
		except GraphError as exc:
			raise DecodeError(f"decoded graph is invalid: {exc}") from exc
		return g

	@staticmethod
	def _edge_labels(state: DecodeState, j: int, nu: int) -> frozenset[int]:
		if j < nu:
			sets = state.labels.get(Part.UNDIRECTED)
			return sets[j] if sets is not None else frozenset()
		sets = state.labels.get(Part.DIRECTED)
		return sets[j - nu] if sets is not None else frozenset()

	# -- lengths ------------------------------------------------------------------

	def length_of(self, stats: GraphStats, theoretical: bool = False) -> int | float:
		"""The codeword length of a graph with these counts (no canonical form)."""
		ctx = self._context
		return sum(
			(comp.length(stats, ctx, theoretical) for comp in self.components),
			0.0 if theoretical else 0,
		)

	def length(self, g: Graph, theoretical: bool = False) -> int | float:
		"""The codeword length of ``g``: an int, or a float if ``theoretical``."""
		self.check(g)
		return _backend.active().code_length(self, g, theoretical)


def _label_sets(g: Graph, part: Part) -> list[frozenset[int]]:
	if part is Part.VERTEX:
		return list(g.vertex_labels)
	kind = UndirectedEdge if part is Part.UNDIRECTED else DirectedEdge
	return [e.labels for e in g.edges if isinstance(e, kind)]


# -- convenience functions --------------------------------------------------------


def _code_for(
	g: Graph, graph_type: GraphType | None, config: CodeConfig | None
) -> GraphCode:
	t = g.minimal_type() if graph_type is None else graph_type
	return GraphCode(t, g.alphabets, config or CodeConfig())


def encode(
	g: Graph, graph_type: GraphType | None = None, config: CodeConfig | None = None
) -> Bits:
	"""The codeword of ``g`` as ``graph_type`` (default: its minimal type)."""
	return _code_for(g, graph_type, config).encode(g)


def decode(
	bits: Bits | str,
	graph_type: GraphType,
	alphabets: Alphabets,
	config: CodeConfig | None = None,
) -> Graph:
	"""Decode a codeword of ``graph_type`` with the given alphabets."""
	return GraphCode(graph_type, alphabets, config or CodeConfig()).decode(bits)


def length(
	g: Graph,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
) -> int | float:
	"""The codeword length of ``g`` as ``graph_type`` (default: its minimal type)."""
	return _code_for(g, graph_type, config).length(g, theoretical)


def view_offset(t1: GraphType, t2: GraphType) -> int:
	"""Bits added by encoding a graph of type ``t1`` with the code of ``t2``.

	The result depends only on the two types, under every count code. It assumes
	that a part which is unlabeled under ``t1`` but labeled under ``t2`` gets an
	alphabet of one label, as :meth:`Graph.as_type` does for a fresh graph.
	"""
	if not t1 <= t2:
		raise CodeError(f"{t2} is not a more general type than {t1}")
	u1, d1 = _parts_present(t1)
	u2, d2 = _parts_present(t2)
	offset = int(u2 and not u1) + int(d2 and not d1)
	for part, p1, p2 in (
		(Part.VERTEX, True, True),
		(Part.UNDIRECTED, u1, u2),
		(Part.DIRECTED, d1, d2),
	):
		multi1 = p1 and t1.labeling(part) is Labeling.MULTI
		multi2 = p2 and t2.labeling(part) is Labeling.MULTI
		offset += int(multi2) - int(multi1)
	return offset

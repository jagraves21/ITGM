"""Compression modes and the label layout of a compressed graph.

A :class:`Scheme` is everything the sender and the receiver agree on before a
compressed graph is sent: the data graph's type and alphabets, the pattern, and
the mode. From these alone it fixes the new labels that compression adds and
the type of the compressed graph, so that the receiver knows the compressed
graph's code before reading it.

New labels are appended after a part's own labels, in this order:

=============  ==================================================================
Part           Labels
=============  ==================================================================
vertex         the data's labels; ``Λ`` (compressed vertex); ``β`` (bridge,
               lossless only)
undirected     the data's labels; one *port* per pattern vertex; one
               *pattern-edge* label per undirected pattern edge (if the part is
               multi-labeled); one *vertex-label copy* per vertex label (if the
               vertices are multi-labeled and undirected edges are allowed)
directed       the data's labels; one *tail port* per pattern vertex; one *head
               port* per pattern vertex; one pattern-edge label per directed
               pattern edge (if multi-labeled); vertex-label copies (if the
               vertices are multi-labeled and the data has only directed edges)
=============  ==================================================================

Only the lossless mode adds edge labels. A part that is unlabeled in the data is
first viewed as labeled with label 0 wherever the compressed graph needs labels
there, as :meth:`~itgm.graphs.graph.Graph.as_type` does.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field, replace

from itgm.errors import CompressionError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, Part


class Mode(enum.Enum):
	"""How compression treats the edges at an instance.

	``COLLAPSING``: lossy. Each instance becomes one vertex; edges that end up
	identical (same endpoints and labels) merge into one, unless the data type
	is a multigraph type, and loops are dropped unless the type allows them.

	``NON_COLLAPSING``: lossy. Like ``COLLAPSING``, but every edge is kept, so the
	compressed graph is a multigraph with loops.

	``LOSSLESS``: every edge is kept and labeled with where it attached inside
	each instance, so the data graph can be rebuilt from the compressed graph and
	the pattern.
	"""

	COLLAPSING = "collapsing"
	NON_COLLAPSING = "non-collapsing"
	LOSSLESS = "lossless"

	@classmethod
	def of(cls, mode: Mode | str) -> Mode:
		"""``mode`` itself, or the mode named by a string such as ``"lossless"``."""
		if isinstance(mode, Mode):
			return mode
		try:
			return cls(mode)
		except ValueError:
			names = ", ".join(repr(m.value) for m in cls)
			raise CompressionError(
				f"unknown compression mode {mode!r}; expected one of {names}"
			) from None


def _view_size(labeling: Labeling, size: int) -> int:
	"""The size of a part's own labels once it is viewed as labeled."""
	return max(1, size) if labeling is Labeling.NONE else size


@dataclass(frozen=True)
class Scheme:
	"""The agreed-on settings of one compression, and the label layout they fix.

	Build one with :meth:`of`. Offsets are ``None`` when a block of labels is
	not used.
	"""

	data_type: GraphType
	alphabets: Alphabets
	pattern: Graph
	mode: Mode

	# Vertex labels.
	vertex_base: int = field(init=False)
	lam: int = field(init=False)
	bridge: int | None = field(init=False)
	# Edge labels: (part) -> offset of each block.
	edge_base: dict[Part, int] = field(init=False, repr=False)
	ports: dict[Part, int] = field(init=False, repr=False)
	head_ports: int | None = field(init=False, repr=False)
	pattern_edges: dict[Part, int] = field(init=False, repr=False)
	copies: tuple[Part, int] | None = field(init=False, repr=False)
	pattern_edge_index: dict[int, tuple[Part, int]] = field(init=False, repr=False)
	compressed_alphabets: Alphabets = field(init=False)
	compressed_type: GraphType = field(init=False)

	@classmethod
	def of(
		cls,
		pattern: Graph,
		data_type: GraphType,
		alphabets: Alphabets,
		mode: Mode | str = Mode.LOSSLESS,
	) -> Scheme:
		return cls(data_type, alphabets, pattern, Mode.of(mode))

	def __post_init__(self) -> None:
		t, a, h = self.data_type, self.alphabets, self.pattern
		lossless = self.mode is Mode.LOSSLESS
		has_u = t.directedness is not Directedness.DIRECTED
		has_d = t.directedness is not Directedness.UNDIRECTED
		p = h.num_vertices
		s = object.__setattr__

		vbase = _view_size(t.vertex_labeling, a.vertex)
		s(self, "vertex_base", vbase)
		s(self, "lam", vbase)
		s(self, "bridge", vbase + 1 if lossless else None)
		vsize = vbase + (2 if lossless else 1)

		edge_base: dict[Part, int] = {}
		ports: dict[Part, int] = {}
		pattern_edges: dict[Part, int] = {}
		head_ports = None
		copies = None
		sizes = {Part.UNDIRECTED: a.undirected, Part.DIRECTED: a.directed}
		if lossless:
			host = Part.UNDIRECTED if has_u else Part.DIRECTED
			index: dict[int, tuple[Part, int]] = {}
			for part, present, cols in (
				(Part.UNDIRECTED, has_u, h.undirected_edges()),
				(Part.DIRECTED, has_d, h.directed_edges()),
			):
				if not present:
					continue
				size = _view_size(t.labeling(part), sizes[part])
				edge_base[part] = size
				ports[part] = size
				size += p
				if part is Part.DIRECTED:
					head_ports = size
					size += p
				if t.labeling(part) is Labeling.MULTI:
					pattern_edges[part] = size
					for j, k in enumerate(cols):
						index[k] = (part, size + j)
					size += len(cols)
				if t.vertex_labeling is Labeling.MULTI and part is host:
					copies = (part, size)
					size += a.vertex
				sizes[part] = size
			s(self, "pattern_edge_index", index)
		else:
			s(self, "pattern_edge_index", {})
		s(self, "edge_base", edge_base)
		s(self, "ports", ports)
		s(self, "head_ports", head_ports)
		s(self, "pattern_edges", pattern_edges)
		s(self, "copies", copies)
		s(
			self,
			"compressed_alphabets",
			Alphabets(vsize, sizes[Part.UNDIRECTED], sizes[Part.DIRECTED]),
		)

		ctype = replace(t, vertex_labeling=max(t.vertex_labeling, Labeling.SINGLE))
		if self.mode is not Mode.COLLAPSING:
			ctype = replace(ctype, multi=True, loops=True)
		if lossless:
			ctype = replace(
				ctype,
				undirected_labeling=Labeling.MULTI
				if has_u
				else ctype.undirected_labeling,
				directed_labeling=Labeling.MULTI if has_d else ctype.directed_labeling,
			)
		s(self, "compressed_type", ctype)

	# -- views of the data's own labels -------------------------------------------

	def view_vertex_labels(self, labels: frozenset[int]) -> frozenset[int]:
		"""A data vertex's labels in the compressed graph."""
		if self.data_type.vertex_labeling is Labeling.NONE:
			return _ZERO
		return labels

	def view_edge_labels(self, part: Part, labels: frozenset[int]) -> frozenset[int]:
		"""A data edge's own labels in the compressed graph."""
		if part in self.edge_base and self.data_type.labeling(part) is Labeling.NONE:
			return _ZERO
		return labels

	def unview_vertex_labels(self, labels: frozenset[int]) -> frozenset[int]:
		if self.data_type.vertex_labeling is Labeling.NONE:
			return frozenset()
		return labels

	def unview_edge_labels(self, part: Part, labels: frozenset[int]) -> frozenset[int]:
		if self.data_type.labeling(part) is Labeling.NONE:
			return frozenset()
		return labels

	# -- new labels ---------------------------------------------------------------

	def port(self, part: Part, x: int, head: bool = False) -> int:
		"""The port label of pattern vertex ``x`` (as a head, for ``head``)."""
		if head:
			return self.head_ports + x  # type: ignore[operator]
		return self.ports[part] + x


_ZERO = frozenset({0})

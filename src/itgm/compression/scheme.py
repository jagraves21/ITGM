"""Compression modes, and what the sender and the receiver agree on.

A :class:`Scheme` is everything both sides know before a compressed graph is
sent: the data graph's type and alphabets, the pattern, and the mode. It fixes
the compressed graph's alphabets and type, so the receiver knows the compressed
graph's code before reading it.

In every mode the compressed graph's vertices are labeled, and each instance
becomes a vertex with the new label ``Λ``, appended after the data's vertex
labels (an unlabeled vertex part is first viewed as labeled with label 0, as
:meth:`~itgm.graphs.graph.Graph.as_type` does). The edge labels do not change,
except in the ``lossless-ports`` mode (see :mod:`~itgm.compression.ports`).

The lossless modes also use the data's *content type*: the declared type without
the features the data does not use. The receiver reads it from the codeword's
header (see :mod:`~itgm.compression.header`).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field, replace

from itgm.compression.ports import PortLayout
from itgm.errors import CompressionError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType, Labeling
from itgm.graphs.labels import Alphabets, Part


class Mode(enum.Enum):
	"""How compression treats the edges at an instance.

	``COLLAPSING``: lossy. Each instance becomes one vertex; edges that end up
	identical (same endpoints and labels) merge into one unless the data type
	allows parallel edges, and loops are dropped unless it allows loops.

	``NON_COLLAPSING``: lossy. Like ``COLLAPSING``, but every edge is kept, so the
	compressed graph is a multigraph with loops.

	``LOSSLESS``: the non-collapsing graph, plus the *attachments*: where each
	edge was attached inside each instance, and any labels the instances had
	beyond the pattern's. The data graph can be rebuilt from both and the
	pattern.

	``LOSSLESS_PORTS``: lossless too, but the attachments are written into the
	compressed graph as new labels (*ports*) instead of being sent after it (see
	:mod:`~itgm.compression.ports`).
	"""

	COLLAPSING = "collapsing"
	NON_COLLAPSING = "non-collapsing"
	LOSSLESS = "lossless"
	LOSSLESS_PORTS = "lossless-ports"

	@property
	def lossless(self) -> bool:
		"""Whether the data graph can be rebuilt."""
		return self in (Mode.LOSSLESS, Mode.LOSSLESS_PORTS)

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


@dataclass(frozen=True)
class Scheme:
	"""The agreed-on settings of one compression. Build one with :meth:`of`."""

	data_type: GraphType
	alphabets: Alphabets
	pattern: Graph
	mode: Mode
	content: GraphType | None = None
	"""The content type (see :func:`~itgm.compression.header.content_type`). It
	defaults to ``data_type``, for data that uses everything its type allows."""

	lam: int = field(init=False)
	"""The label ``Λ`` of the vertices that stand for instances."""
	ports: PortLayout | None = field(init=False, repr=False)
	"""The port labels (``lossless-ports`` mode only)."""
	compressed_alphabets: Alphabets = field(init=False)
	compressed_type: GraphType = field(init=False)
	"""The compressed graph's type. Collapsing compression adds parallel edges
	to it when edges with different labels end up parallel (this costs no bits:
	see :func:`~itgm.codes.view_offset`)."""

	@classmethod
	def of(
		cls,
		pattern: Graph,
		data_type: GraphType,
		alphabets: Alphabets,
		mode: Mode | str = Mode.LOSSLESS,
		content: GraphType | None = None,
	) -> Scheme:
		return cls(data_type, alphabets, pattern, Mode.of(mode), content)

	def __post_init__(self) -> None:
		t, a = self.data_type, self.alphabets
		s = object.__setattr__
		if self.content is None:
			s(self, "content", t)
		lam = max(1, a.vertex) if t.vertex_labeling is Labeling.NONE else a.vertex
		s(self, "lam", lam)
		ctype = replace(t, vertex_labeling=max(t.vertex_labeling, Labeling.SINGLE))
		if self.mode is not Mode.COLLAPSING:
			ctype = replace(ctype, multi=True, loops=True)
		if self.mode is Mode.LOSSLESS_PORTS:
			layout = PortLayout.of(t, self.content, a, self.pattern, lam)
			s(self, "ports", layout)
			s(self, "compressed_alphabets", layout.alphabets)
			ctype = PortLayout.compressed_type(ctype)
		else:
			s(self, "ports", None)
			s(
				self,
				"compressed_alphabets",
				Alphabets(lam + 1, a.undirected, a.directed),
			)
		s(self, "compressed_type", ctype)

	def view_vertex_labels(self, labels: frozenset[int]) -> frozenset[int]:
		"""A data vertex's labels in the compressed graph."""
		if self.data_type.vertex_labeling is Labeling.NONE:
			return _ZERO
		return labels

	def unview_vertex_labels(self, labels: frozenset[int]) -> frozenset[int]:
		"""A compressed graph's (non-``Λ``) vertex labels in the data."""
		if self.data_type.vertex_labeling is Labeling.NONE:
			return frozenset()
		return labels

	def view_edge_labels(self, part: Part, labels: frozenset[int]) -> frozenset[int]:
		"""A data edge's own labels in the compressed graph: label 0 for an
		unlabeled part that ports make labeled."""
		if self.ports is not None and self.data_type.labeling(part) is Labeling.NONE:
			return _ZERO
		return labels

	def unview_edge_labels(self, part: Part, labels: frozenset[int]) -> frozenset[int]:
		"""A compressed graph's own edge labels in the data."""
		if self.ports is not None and self.data_type.labeling(part) is Labeling.NONE:
			return frozenset()
		return labels

	def multi_labeled(self, part: Part) -> bool:
		"""Whether instances may carry more labels than the pattern in ``part``."""
		return self.content.labeling(part) is Labeling.MULTI


_ZERO = frozenset({0})

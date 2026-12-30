"""The changes that turn the norm into what is in the data, and what they cost.

A near match lays a part of the norm over the data (see :mod:`itgad.near`). Its changes
are what it takes to get from the norm to that part of the data. An
extra part is an edge that is attached to an instance (see :mod:`itgad.extra`). GBAD
counts each change as 1; :class:`Costs` can weigh the kinds differently.
"""

from __future__ import annotations

import enum
import math
from collections.abc import Sequence
from dataclasses import dataclass, fields
from numbers import Real

from itgad.errors import AnomalyError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType, Labeling
from itgm.graphs.labels import Part


class ChangeKind(enum.Enum):
	"""What is different."""

	VERTEX_LABEL = "vertex-label"
	EDGE_LABEL = "edge-label"
	MISSING_VERTEX = "missing-vertex"
	MISSING_EDGE = "missing-edge"
	EXTRA_VERTEX = "extra-vertex"
	EXTRA_EDGE = "extra-edge"


@dataclass(frozen=True, slots=True)
class Change:
	"""One difference from the norm."""

	kind: ChangeKind
	where: int
	"""The norm's vertex or edge, or the data's if it is extra."""
	label: int | None = None
	"""The label of the norm that is not there, if a label changed."""
	found: int | None = None
	"""The label that is there instead. ``None`` in a multi-labeled part, where a label
	can only be missing: labels beyond the norm's are not a difference."""


@dataclass(frozen=True)
class Costs:
	"""The cost of each kind of change, a number above 0.

	GBAD's costs are all 1, the default. The score is the cost times the frequency
	(for an extra part, the average cost times its share of the extra parts), and the
	lowest is the most anomalous, so a **lower** cost makes a kind of change count
	as **more** anomalous.
	"""

	vertex_label: float = 1
	edge_label: float = 1
	missing_vertex: float = 1
	missing_edge: float = 1
	extra_vertex: float = 1
	extra_edge: float = 1

	def __post_init__(self) -> None:
		for field in fields(self):
			value = getattr(self, field.name)
			number = isinstance(value, Real) and not isinstance(value, bool)
			if not number or not 0 < value < math.inf:
				raise AnomalyError(
					f"the cost {field.name} must be a number above 0, got {value!r}"
				)

	def of(self, changes: Sequence[Change]) -> float:
		"""The cost of all the changes together."""
		kinds = [c.kind for c in changes]
		return (
			self.vertex_label * kinds.count(ChangeKind.VERTEX_LABEL)
			+ self.edge_label * kinds.count(ChangeKind.EDGE_LABEL)
			+ self.missing_vertex * kinds.count(ChangeKind.MISSING_VERTEX)
			+ self.missing_edge * kinds.count(ChangeKind.MISSING_EDGE)
			+ self.extra_vertex * kinds.count(ChangeKind.EXTRA_VERTEX)
			+ self.extra_edge * kinds.count(ChangeKind.EXTRA_EDGE)
		)


def changes_of(
	data: Graph,
	norm: Graph,
	data_type: GraphType,
	vertices: Sequence[int],
	edges: Sequence[int],
) -> tuple[Change, ...]:
	"""The changes of the near match that lays ``norm`` over these data vertices and
	edges, in which -1 stands for a missing one: vertices first, each part in order."""

	def labels(kind, x, have, want, part) -> list[Change]:
		if data_type.labeling(part) is Labeling.MULTI:
			return [Change(kind, x, label) for label in sorted(want - have)]
		if want == have:
			return []
		return [Change(kind, x, *want, *have)]

	out: list[Change] = []
	for x, v in enumerate(vertices):
		if v < 0:
			out.append(Change(ChangeKind.MISSING_VERTEX, x))
			continue
		have, want = data.vertex_labels[v], norm.vertex_labels[x]
		out += labels(ChangeKind.VERTEX_LABEL, x, have, want, Part.VERTEX)
	for k, e in enumerate(edges):
		if e < 0:
			out.append(Change(ChangeKind.MISSING_EDGE, k))
			continue
		h = norm.edges[k]
		out += labels(ChangeKind.EDGE_LABEL, k, data.edges[e].labels, h.labels, h.part)
	return tuple(out)

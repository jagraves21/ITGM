"""Graph types: the flags that describe a restriction of the general graph.

ITGM's general graph is a multi-labeled mixed multi-hypergraph with loops. A
:class:`GraphType` restricts it along seven independent flags. Types are
partially ordered: ``t1 <= t2`` means every graph of type ``t1`` can be viewed as
a graph of type ``t2``.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, fields

from itgm.errors import GraphError
from itgm.graphs.labels import Part


class Directedness(enum.Enum):
	"""Which kinds of edges a graph may have."""

	UNDIRECTED = "undirected"
	DIRECTED = "directed"
	MIXED = "mixed"

	def __le__(self, other: Directedness) -> bool:
		if not isinstance(other, Directedness):
			return NotImplemented
		return self is other or other is Directedness.MIXED

	def __or__(self, other: Directedness) -> Directedness:
		if not isinstance(other, Directedness):
			return NotImplemented
		return self if self is other else Directedness.MIXED


class Labeling(enum.IntEnum):
	"""How many labels each element of one part carries.

	``NONE``: none. ``SINGLE``: exactly one. ``MULTI``: a non-empty set.
	Ordered ``NONE < SINGLE < MULTI``.
	"""

	NONE = 0
	SINGLE = 1
	MULTI = 2

	def fits(self, num_labels: int) -> bool:
		"""Return whether an element with ``num_labels`` labels fits this labeling."""
		if self is Labeling.NONE:
			return num_labels == 0
		if self is Labeling.SINGLE:
			return num_labels == 1
		return num_labels >= 1

	@classmethod
	def of_sizes(cls, sizes: list[int] | tuple[int, ...]) -> Labeling:
		"""Return the most restrictive labeling that fits every size in ``sizes``.

		Raises :class:`~itgm.errors.GraphError` if labeled and unlabeled elements
		are mixed. An empty list of sizes gives ``NONE``.
		"""
		if not sizes or max(sizes) == 0:
			return cls.NONE
		if min(sizes) == 0:
			raise GraphError("some elements are labeled and others are not")
		return cls.SINGLE if max(sizes) == 1 else cls.MULTI


@dataclass(frozen=True, slots=True)
class GraphType:
	"""A restriction of the general graph, given by seven independent flags.

	The defaults describe the most restrictive type: a simple, undirected,
	unlabeled graph without loops.
	"""

	directedness: Directedness = Directedness.UNDIRECTED
	hyper: bool = False
	multi: bool = False
	loops: bool = False
	vertex_labeling: Labeling = Labeling.NONE
	undirected_labeling: Labeling = Labeling.NONE
	directed_labeling: Labeling = Labeling.NONE

	def __post_init__(self) -> None:
		if not isinstance(self.directedness, Directedness):
			raise GraphError(
				f"directedness must be a Directedness: {self.directedness!r}"
			)
		for name in ("hyper", "multi", "loops"):
			if not isinstance(getattr(self, name), bool):
				raise GraphError(f"{name} must be a bool, got {getattr(self, name)!r}")
		for name in ("vertex_labeling", "undirected_labeling", "directed_labeling"):
			value = getattr(self, name)
			if not isinstance(value, Labeling):
				raise GraphError(f"{name} must be a Labeling, got {value!r}")

	@classmethod
	def general(cls) -> GraphType:
		"""The multi-labeled mixed multi-hypergraph with loops."""
		return cls(
			directedness=Directedness.MIXED,
			hyper=True,
			multi=True,
			loops=True,
			vertex_labeling=Labeling.MULTI,
			undirected_labeling=Labeling.MULTI,
			directed_labeling=Labeling.MULTI,
		)

	@classmethod
	def simple(cls) -> GraphType:
		"""A simple undirected unlabeled graph without loops."""
		return cls()

	def labeling(self, part: Part) -> Labeling:
		"""Return the labeling flag for ``part``."""
		return getattr(self, f"{part.value}_labeling")

	def __le__(self, other: GraphType) -> bool:
		if not isinstance(other, GraphType):
			return NotImplemented
		return all(
			getattr(self, f.name) <= getattr(other, f.name) for f in fields(GraphType)
		)

	def __ge__(self, other: GraphType) -> bool:
		if not isinstance(other, GraphType):
			return NotImplemented
		return other <= self

	def __lt__(self, other: GraphType) -> bool:
		if not isinstance(other, GraphType):
			return NotImplemented
		return self <= other and self != other

	def __gt__(self, other: GraphType) -> bool:
		if not isinstance(other, GraphType):
			return NotImplemented
		return other < self

	def __or__(self, other: GraphType) -> GraphType:
		"""The smallest type that both ``self`` and ``other`` are restrictions of."""
		if not isinstance(other, GraphType):
			return NotImplemented
		values = {}
		for f in fields(GraphType):
			a, b = getattr(self, f.name), getattr(other, f.name)
			values[f.name] = a | b if isinstance(a, Directedness) else max(a, b)
		return GraphType(**values)

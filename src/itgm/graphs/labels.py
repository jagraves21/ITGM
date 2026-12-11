"""Label alphabets and label maps.

Labels are integers ``0 .. n-1`` internally. There is one alphabet for each
*part* of a graph: vertices, undirected edges and directed edges. A graph only
needs each alphabet's size (:class:`Alphabets`); the names behind the integers
live in optional :class:`LabelMap` objects, used for input, output and display.
"""

from __future__ import annotations

import enum
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import dataclass

from itgm.errors import GraphError


class Part(enum.Enum):
	"""A part of a graph that carries its own label alphabet."""

	VERTEX = "vertex"
	UNDIRECTED = "undirected"
	DIRECTED = "directed"


def _check_size(name: str, value: object) -> None:
	if isinstance(value, bool) or not isinstance(value, int) or value < 0:
		raise GraphError(f"alphabet size {name} must be an int >= 0, got {value!r}")


@dataclass(frozen=True, slots=True)
class Alphabets:
	"""The sizes of the vertex, undirected-edge and directed-edge alphabets."""

	vertex: int = 0
	undirected: int = 0
	directed: int = 0

	def __post_init__(self) -> None:
		_check_size("vertex", self.vertex)
		_check_size("undirected", self.undirected)
		_check_size("directed", self.directed)

	def size(self, part: Part) -> int:
		"""Return the size of the alphabet for ``part``."""
		return getattr(self, part.value)

	def extend(self, part: Part, k: int) -> Alphabets:
		"""Return a copy with ``k`` new labels appended to the alphabet of ``part``.

		The new labels are ``n, n+1, ..., n+k-1`` where ``n`` is the old size.
		"""
		if isinstance(k, bool) or not isinstance(k, int) or k < 0:
			raise GraphError(f"cannot extend an alphabet by {k!r} labels")
		sizes = {p.value: self.size(p) for p in Part}
		sizes[part.value] += k
		return Alphabets(**sizes)


class LabelMap:
	"""An immutable two-way map between label integers ``0 .. n-1`` and names.

	Names may be any hashable values (usually strings) and must be distinct.
	"""

	__slots__ = ("_names", "_index")

	def __init__(self, names: Iterable[Hashable] = ()) -> None:
		self._names: tuple[Hashable, ...] = tuple(names)
		self._index: dict[Hashable, int] = {}
		for i, name in enumerate(self._names):
			if name in self._index:
				raise GraphError(f"duplicate label name {name!r}")
			self._index[name] = i

	@classmethod
	def from_names(cls, names: Iterable[Hashable]) -> LabelMap:
		"""Build a map in which ``names[i]`` is the name of label ``i``."""
		return cls(names)

	def name(self, label: int) -> Hashable:
		"""Return the name of ``label``."""
		if isinstance(label, bool) or not isinstance(label, int) or label < 0:
			raise GraphError(f"label must be an int >= 0, got {label!r}")
		try:
			return self._names[label]
		except IndexError:
			raise GraphError(f"label {label} is not in this map") from None

	def index(self, name: Hashable) -> int:
		"""Return the label integer whose name is ``name``."""
		try:
			return self._index[name]
		except KeyError:
			raise GraphError(f"no label named {name!r}") from None

	def extend(self, names: Iterable[Hashable]) -> LabelMap:
		"""Return a copy with ``names`` appended as new labels ``n, n+1, ...``."""
		return LabelMap((*self._names, *names))

	@property
	def names(self) -> tuple[Hashable, ...]:
		"""All names, in label order."""
		return self._names

	def __len__(self) -> int:
		return len(self._names)

	def __iter__(self) -> Iterator[Hashable]:
		return iter(self._names)

	def __contains__(self, name: object) -> bool:
		return name in self._index

	def __eq__(self, other: object) -> bool:
		if not isinstance(other, LabelMap):
			return NotImplemented
		return self._names == other._names

	def __hash__(self) -> int:
		return hash(self._names)

	def __repr__(self) -> str:
		return f"LabelMap({list(self._names)!r})"


@dataclass(frozen=True, slots=True)
class LabelMaps:
	"""Optional label maps for the vertex, undirected-edge and directed-edge parts."""

	vertex: LabelMap | None = None
	undirected: LabelMap | None = None
	directed: LabelMap | None = None

	def __post_init__(self) -> None:
		for part in Part:
			value = self.get(part)
			if value is not None and not isinstance(value, LabelMap):
				raise GraphError(
					f"{part.value} label map must be a LabelMap or None, got {value!r}"
				)

	def get(self, part: Part) -> LabelMap | None:
		"""Return the map for ``part``, or ``None`` if there is none."""
		return getattr(self, part.value)

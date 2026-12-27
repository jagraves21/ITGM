"""Instance lists, and where the search keeps them.

The search saves, loads and drops the instance list of each pattern through a
:class:`Store`, and does not know where the lists are. :class:`MemoryStore` keeps them
in memory, and :class:`~itgm.mining.disk.DiskStore` in a results folder. For a search
that extends one pattern at a time, :class:`~itgm.mining.spilling.SpillingStore` does.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from array import array
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from itgm.compression import Instance
from itgm.graphs.graph import Graph

if TYPE_CHECKING:
	from itgm.mining.result import MinedPattern, Progress


class InstanceList(Sequence[Instance]):
	"""The instances of one pattern, packed as numbers.

	Every instance takes the same room: its data vertices in the order of the
	pattern's vertices, then its data edges in the order of the pattern's edges.
	They are sorted by their keys (see :meth:`~itgm.mining.extend.Extender.key`), so
	the first one is the pattern's smallest instance.
	"""

	def __init__(
		self, num_vertices: int, num_edges: int, rows: Iterable[Sequence[int]] = ()
	) -> None:
		self.num_vertices, self.num_edges = num_vertices, num_edges
		self.numbers = array("i")
		for row in rows:
			self.numbers.extend(row)

	@classmethod
	def of(cls, num_vertices: int, num_edges: int, numbers: array) -> InstanceList:
		"""The list whose rows, one after another, are ``numbers``."""
		self = cls(num_vertices, num_edges)
		self.numbers = numbers
		return self

	@property
	def width(self) -> int:
		return self.num_vertices + self.num_edges

	def __len__(self) -> int:
		return len(self.numbers) // self.width

	def rows(self) -> Iterator[tuple[tuple[int, ...], tuple[int, ...]]]:
		"""Each instance's vertices and edges."""
		numbers, width, n = self.numbers, self.width, self.num_vertices
		for i in range(0, len(numbers), width):
			yield tuple(numbers[i : i + n]), tuple(numbers[i + n : i + width])

	def row(self, i: int) -> tuple[tuple[int, ...], tuple[int, ...]]:
		start, n = i * self.width, self.num_vertices
		numbers = self.numbers
		return (
			tuple(numbers[start : start + n]),
			tuple(numbers[start + n : start + self.width]),
		)

	def __getitem__(self, i):
		if isinstance(i, slice):
			return [self[j] for j in range(*i.indices(len(self)))]
		if not -len(self) <= i < len(self):
			raise IndexError(f"no instance {i} in a list of {len(self)}")
		return Instance._of(*self.row(i % len(self)))

	def __iter__(self) -> Iterator[Instance]:
		for vertices, edges in self.rows():
			yield Instance._of(vertices, edges)


@dataclass(frozen=True)
class Level:
	"""What the search knows when it has finished a size."""

	size: int
	patterns: list[MinedPattern]
	"""The patterns of this size, by ID."""
	links: list[tuple[int, int]]
	"""``(parent, child)`` for every step that leads to one of them, sorted. Empty
	unless the extension graph is wanted."""
	generators: dict[int, list[tuple[int, ...]]]
	"""The automorphisms of those whose generators are known already."""
	next_id: int
	progress: Progress
	"""How far the whole search has come."""
	smallest: dict[int, tuple[int, ...]]
	"""The key of the smallest instance of each of the best patterns."""
	beam: list[int] | None = None
	"""In a beam search, the IDs of the patterns of this size to extend, sorted."""


class Store(ABC):
	"""Keeps the instance lists of the size being built and of the one before."""

	@abstractmethod
	def start(self, size: int) -> None:
		"""Get ready for the patterns of the next size."""

	@abstractmethod
	def save(self, number: int, pattern: Graph, instances: InstanceList) -> None:
		"""Keep the instance list of the pattern with this ID."""

	@abstractmethod
	def load(self, number: int, pattern: Graph) -> InstanceList:
		"""The instance list of a pattern of the size being built or the one before."""

	def drop(self, number: int) -> None:  # noqa: B027
		"""The list of this pattern is not needed to search further."""

	def discard(self, number: int) -> None:
		"""The same from a search that knows itself which lists the result needs, so
		that this one can go in any case."""
		self.drop(number)

	def commit(self, level: Level) -> None:  # noqa: B027
		"""The size being built is finished."""

	def abandon(self) -> None:  # noqa: B027
		"""The size being built cannot be finished."""

	def close(self) -> None:  # noqa: B027
		"""Close any open files."""

	saves_state = False
	"""Whether a search that extends one pattern at a time can be resumed, and so must
	remember every pattern that it found."""


class MemoryStore(Store):
	"""Keeps the instance lists in memory.

	``keep`` says whether lists are kept after the search is done with them:
	``"none"``, those of the ``"best"`` patterns so far, or ``"all"``.
	"""

	def __init__(self, keep: str = "none") -> None:
		self._keep = keep
		self._lists: dict[int, InstanceList] = {}

	def __len__(self) -> int:
		"""How many lists there are."""
		return len(self._lists)

	def start(self, size: int) -> None:
		pass

	def save(self, number: int, pattern: Graph, instances: InstanceList) -> None:
		self._lists[number] = instances

	def load(self, number: int, pattern: Graph | None = None) -> InstanceList:
		return self._lists[number]

	def drop(self, number: int) -> None:
		if self._keep == "none":
			del self._lists[number]

	def discard(self, number: int) -> None:
		self._lists.pop(number, None)

	def commit(self, level: Level) -> None:
		if self._keep == "best":
			wanted = {*level.progress.top, *(p.id for p in level.patterns)}
			self._lists = {i: x for i, x in self._lists.items() if i in wanted}

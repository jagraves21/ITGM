"""Instance lists, and where the search keeps them.

The search saves, loads and drops the instance list of each pattern through a
store, and does not know where the lists are. :class:`MemoryStore` keeps them in
memory.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable, Iterator, Sequence

from itgm.compression import Instance


class InstanceList(Sequence[Instance]):
	"""The instances of one pattern, packed as numbers.

	Every instance takes the same room: its data vertices in the order of the
	pattern's vertices, then its data edges in the order of the pattern's edges.
	They are sorted by their edges (as sorted lists), or by their vertex for a
	pattern without edges, so the first one is the pattern's smallest instance.
	"""

	def __init__(
		self, num_vertices: int, num_edges: int, rows: Iterable[Sequence[int]] = ()
	) -> None:
		self.num_vertices, self.num_edges = num_vertices, num_edges
		self.numbers = array("i")
		for row in rows:
			self.numbers.extend(row)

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

	def smallest(self) -> tuple[int, ...]:
		"""The first instance as a sorted list of edges, or its vertex."""
		vertices, edges = self.row(0)
		return tuple(sorted(edges)) or vertices


class MemoryStore:
	"""Keeps the instance lists in memory."""

	def __init__(self) -> None:
		self._lists: dict[int, InstanceList] = {}

	def save(self, pattern: int, instances: InstanceList) -> None:
		"""Keep the instance list of the pattern with this number."""
		self._lists[pattern] = instances

	def load(self, pattern: int) -> InstanceList:
		return self._lists[pattern]

	def drop(self, pattern: int) -> None:
		"""Forget a list that is no longer needed."""
		del self._lists[pattern]

"""Which pattern a search that extends one at a time takes next.

A :class:`Waiting` holds the patterns that are still to be extended:

:class:`BestFirst`
    takes the best of all.
:class:`DepthFirst`
    takes the best of those that came from the last pattern extended or, if there are
    none left, from the one before it.
:class:`RandomWalks`
    walks from a single vertex or edge to a pattern one step larger, and so on. At each
    step it draws a few at random and goes to the best of them. It takes the first
    pattern on its way that was not extended yet, and goes on from there. When nothing
    larger is left to extend, it starts again.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from heapq import heappop, heappush

from itgm.mining.search import Known
from itgm.mining.settings import BEST_FIRST, DEPTH_FIRST, Settings
from itgm.mining.state import Found, Walks


@dataclass(frozen=True)
class Item:
	"""A pattern to be extended."""

	rank: tuple
	"""Where it stands by its first score. Lower is better."""
	known: Known
	size: int
	num_instances: int

	@property
	def number(self) -> int:
		return self.known.number

	def __lt__(self, other: Item) -> bool:
		return (self.rank, self.number) < (other.rank, other.number)


class Waiting(ABC):
	"""The patterns that are still to be extended."""

	needs_children = False
	"""Whether :meth:`add` needs the ``children``."""

	@abstractmethod
	def __len__(self) -> int: ...

	@abstractmethod
	def add(
		self, items: Sequence[Item], parent: int | None, children: Iterable[int]
	) -> None:
		"""Add the patterns found in a step, best first. ``children`` are the IDs of
		all patterns that came from ``parent``, those found before included. Without a
		parent, they are single vertices or edges."""

	@property
	@abstractmethod
	def next(self) -> Item:
		"""The pattern to extend next. It stays the same until it is taken."""

	@abstractmethod
	def take(self) -> Item:
		"""Remove the next pattern."""

	def left_out(self, number: int) -> None:  # noqa: B027
		"""The pattern that was taken last is not extended."""

	@abstractmethod
	def __iter__(self) -> Iterator[Item]:
		"""The patterns, in an order that :meth:`restore` takes."""

	@property
	def walks(self) -> Walks | None:
		"""What a random search needs to go on, besides the patterns."""
		return None

	@abstractmethod
	def restore(
		self, items: Sequence[Item], found: Sequence[Found], walks: Walks | None
	) -> None:
		"""Go on where another one was. ``found`` are all patterns by ID."""


class BestFirst(Waiting):
	def __init__(self) -> None:
		self._heap: list[Item] = []

	def __len__(self) -> int:
		return len(self._heap)

	def add(
		self, items: Sequence[Item], parent: int | None, children: Iterable[int]
	) -> None:
		for x in items:
			heappush(self._heap, x)

	@property
	def next(self) -> Item:
		return self._heap[0]

	def take(self) -> Item:
		return heappop(self._heap)

	def __iter__(self) -> Iterator[Item]:
		return iter(sorted(self._heap, key=lambda x: x.number))

	def restore(
		self, items: Sequence[Item], found: Sequence[Found], walks: Walks | None
	) -> None:
		self._heap = sorted(items)  # a sorted list is a heap


class DepthFirst(Waiting):
	def __init__(self) -> None:
		self._stack: list[Item] = []

	def __len__(self) -> int:
		return len(self._stack)

	def add(
		self, items: Sequence[Item], parent: int | None, children: Iterable[int]
	) -> None:
		self._stack += reversed(items)

	@property
	def next(self) -> Item:
		return self._stack[-1]

	def take(self) -> Item:
		return self._stack.pop()

	def __iter__(self) -> Iterator[Item]:
		return iter(self._stack)

	def restore(
		self, items: Sequence[Item], found: Sequence[Found], walks: Walks | None
	) -> None:
		self._stack = list(items)


class Random:
	"""Random numbers that are the same in Python and C++: SplitMix64, by G. L. Steele,
	D. Lea and C. H. Flood, "Fast Splittable Pseudorandom Number Generators" (2014)."""

	def __init__(self, seed: int) -> None:
		self.state = seed

	def below(self, n: int) -> int:
		"""A number from 0 to ``n - 1``, for an ``n`` of at most 32 bits."""
		self.state = (self.state + 0x9E3779B97F4A7C15) % (1 << 64)
		x = self.state
		x = (x ^ x >> 30) * 0xBF58476D1CE4E5B9 % (1 << 64)
		x = (x ^ x >> 27) * 0x94D049BB133111EB % (1 << 64)
		x ^= x >> 31
		return (x >> 32) * n >> 32


class RandomWalks(Waiting):
	"""See :mod:`~itgm.mining.waiting`.

	A pattern is *open* while it waits or has an open child. A walk goes only through
	open patterns, so it always ends at a waiting one, and in the end every pattern is
	extended."""

	needs_children = True

	def __init__(self, seed: int, draws: int) -> None:
		self._random, self._draws = Random(seed), draws
		self._items: dict[int, Item] = {}
		"""The waiting patterns, by ID."""
		self._ranks: dict[int, tuple] = {}
		"""Where each open pattern stands."""
		self._start: list[int] = []
		"""The open single vertices and edges."""
		self._children: dict[int, list[int]] = {}
		"""The open children of each pattern that was extended and is open."""
		self._parents: dict[int, list[int | None]] = {}
		"""The patterns that have an open one among their children, by its ID. ``None``
		stands for the start."""
		self._at: int | None = None
		"""Where the walk is: a pattern that was extended, or the start."""
		self._next: Item | None = None

	def __len__(self) -> int:
		return len(self._items)

	def add(
		self, items: Sequence[Item], parent: int | None, children: Iterable[int]
	) -> None:
		for x in items:
			self._items[x.number] = x
			self._parents[x.number], self._ranks[x.number] = [], x.rank
		there = sorted(x for x in children if x in self._parents)
		for x in there:
			self._parents[x].append(parent)
		if parent is None:
			self._start += there
		elif there:
			self._children[parent] = there
			self._at = parent
		else:
			self._close(parent)
			self._at = None

	def _close(self, number: int) -> None:
		"""Nothing that comes from this pattern is left to extend."""
		closed = [number]
		while closed:
			child = closed.pop()
			del self._ranks[child]
			for parent in self._parents.pop(child):
				if parent is None:
					self._start.remove(child)
					continue
				siblings = self._children[parent]
				siblings.remove(child)
				if not siblings:
					del self._children[parent]
					closed.append(parent)

	def _choose(self, there: list[int]) -> int:
		drawn = {self._random.below(len(there)) for _ in range(self._draws)}
		return min((there[i] for i in drawn), key=lambda x: (self._ranks[x], x))

	@property
	def next(self) -> Item:
		if self._next is None:
			at = self._at
			while at not in self._items:
				# The place that the walk had reached can have been closed since.
				there = self._children.get(at, self._start)
				at = self._choose(there)
			self._next = self._items[at]
		return self._next

	def take(self) -> Item:
		x = self.next
		self._next = None
		return self._items.pop(x.number)

	def left_out(self, number: int) -> None:
		self._close(number)
		self._at = None

	def __iter__(self) -> Iterator[Item]:
		return iter(sorted(self._items.values(), key=lambda x: x.number))

	@property
	def walks(self) -> Walks:
		return Walks(
			self._random.state,
			self._at,
			None if self._next is None else self._next.number,
			self._start,
			self._children,
		)

	def restore(
		self, items: Sequence[Item], found: Sequence[Found], walks: Walks | None
	) -> None:
		assert walks is not None
		self._random.state = walks.random
		self._items = {x.number: x for x in items}
		self._at = walks.at
		self._next = None if walks.next is None else self._items[walks.next]
		self._start = list(walks.start)
		self._children = {x: list(there) for x, there in walks.children.items()}
		numbers = (*self._items, *self._children)
		self._ranks = {x: found[x].rank for x in numbers}
		self._parents = {x: [] for x in numbers}
		for x in self._start:
			self._parents[x].append(None)
		for parent, children in self._children.items():
			for x in children:
				self._parents[x].append(parent)


def waiting_for(settings: Settings) -> Waiting:
	"""What a search with these settings starts with."""
	if settings.search == BEST_FIRST:
		return BestFirst()
	if settings.search == DEPTH_FIRST:
		return DepthFirst()
	return RandomWalks(settings.seed, settings.draws)

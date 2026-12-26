"""Depth-first and best-first search, which extend one pattern at a time.

:class:`OrderedSearch` keeps the patterns that are still to be extended, and takes the
best one next: for ``"best-first"`` the best of all, and for ``"depth-first"`` the best
of those that came from the last pattern extended or, if there are none left, from the
one before it. "Best" is by the score of the first stage, or by the user's importance.

A breadth-first search has every pattern of a size before it goes on. Here the patterns
of all sizes are found side by side, so what a breadth-first search does once for each
size goes on all the time:

* Each size has its own duplicate check, which is kept until the end.
* The second stage of the scoring is for the best patterns of each size.
  :class:`Shortlist` scores a pattern again as soon as it is among those, and forgets
  the new score if better patterns push it out.

So when nothing is left to extend, the result is that of a breadth-first search, except
for the numbers of the patterns.
"""

from __future__ import annotations

from bisect import insort
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from heapq import heappop, heappush

from itgm.errors import MiningError
from itgm.graphs import Dataset, Graph
from itgm.mining.hooks import Hooks
from itgm.mining.places import edge_generators
from itgm.mining.result import MinedPattern, SizeCount
from itgm.mining.scoring import RESCORED
from itgm.mining.search import (
	BUSY,
	Built,
	Known,
	Ranked,
	Report,
	Search,
	_NewLevel,
	_Stopped,
)
from itgm.mining.settings import BEST_FIRST, Settings
from itgm.mining.store import InstanceList, Store


@dataclass(frozen=True)
class _Waiting:
	"""A pattern to be extended."""

	rank: tuple
	known: Known
	size: int
	num_instances: int

	def __lt__(self, other: _Waiting) -> bool:
		return (self.rank, self.known.number) < (other.rank, other.known.number)


class Shortlist:
	"""The patterns of one size that can be among the best.

	The first ``again`` of them, by their first score, count with their second one.
	``spare`` more are kept: if the user's importance ranks the others lower after the
	second stage, one of these can be among the best."""

	def __init__(self, again: int, spare: int) -> None:
		self._again, self._room = again, again + spare
		self._first: list[tuple[tuple, int]] = []
		"""The rank by the first score, and the ID, best first."""
		self._items: dict[int, tuple[Ranked, Ranked | None]] = {}

	def __contains__(self, number: int) -> bool:
		return number in self._items

	def add(self, x: Ranked, again: Callable[[Ranked], Ranked]) -> int | None:
		"""Add a pattern, and score it with ``again`` if it is good enough. Returns the
		ID of a pattern that has no room left, which can be the new one."""
		entry = (x.rank, x.pattern.id)
		insort(self._first, entry)
		second = again(x) if entry in self._first[: self._again] else None
		self._items[x.pattern.id] = x, second
		if len(self._first) <= self._room:
			return None
		_, number = self._first.pop()
		del self._items[number]
		return number

	def second(self) -> Iterator[Ranked]:
		"""The patterns that count with their second score."""
		for _, number in self._first[: self._again]:
			second = self._items[number][1]
			assert second is not None  # it was among the first ones since it was added
			yield second

	def __iter__(self) -> Iterator[Ranked]:
		"""The patterns with the scores that count."""
		yield from self.second()
		for _, number in self._first[self._again :]:
			yield self._items[number][0]


class OrderedSearch(Search):
	"""A depth-first or best-first search. The arguments are checked already.

	The first :meth:`step` finds the single vertices and edges, and each other one
	extends a pattern. Patterns of the settings' ``max_size`` are not extended.
	``sizes`` counts what was found of each size so far."""

	def __init__(
		self, data: Dataset, settings: Settings, hooks: Hooks, store: Store
	) -> None:
		super().__init__(data, settings, hooks, store)
		self._waiting: list[_Waiting] = []
		"""For ``"best-first"`` a heap, and for ``"depth-first"`` a stack."""
		self._numbers: set[int] = set()
		"""The IDs of the waiting patterns."""
		self._held = 0
		"""How many instances the waiting patterns have together."""
		self._built: dict[int, Built] = {}
		self._shortlists: dict[int, Shortlist] = {}
		self._found: list[MinedPattern] = []
		self._links: set[tuple[int, int]] = set()
		self._extended = 0
		self._failed = False
		self.skipped = 0
		"""How many patterns :meth:`skip` left out."""

	# -- the result so far --------------------------------------------------------

	@property
	def best(self) -> tuple[MinedPattern, ...]:
		running = (x for found in self._shortlists.values() for x in found)
		return tuple(x.pattern for x in self._top(filter(self._worthy, running)))

	@property
	def patterns(self) -> list[MinedPattern]:
		out = list(self._found)
		if out:
			for found in self._shortlists.values():
				for x in found.second():
					out[x.pattern.id] = x.pattern
		return out

	@patterns.setter
	def patterns(self, value: list[MinedPattern]) -> None:
		self._found = value

	@property
	def links(self) -> list[tuple[int, int]]:
		return sorted(self._links)

	@links.setter
	def links(self, value: list[tuple[int, int]]) -> None:
		self._links = set(value)

	@property
	def exhausted(self) -> bool:
		return bool(self.sizes) and not self._waiting

	# -- searching ----------------------------------------------------------------

	def step(self, report: Report | None = None) -> None:
		"""Extend the next pattern. If the search is stopped inside, what was found is
		kept. If the step fails, the search cannot go on."""
		if self._busy:
			raise MiningError(BUSY)
		if self._failed:
			raise MiningError("the search failed before, so it cannot go on")
		self._busy, self._report, self._failed = True, report, True
		try:
			with suppress(_Stopped):
				if self.sizes:
					self._extend_next()
				else:
					self._start()
			self._failed = False
		finally:
			self._busy, self._report = False, None

	def _start(self) -> None:
		"""Find the single vertices and edges."""
		self._add_all(0, self._extender.single_vertices())
		if self.settings.max_size != 0:
			self._add_all(1, self._extender.single_edges())

	def _add_all(self, size: int, found: Iterable[tuple[Graph, InstanceList]]) -> None:
		new = _NewLevel()
		try:
			for graph, instances in found:
				self._add(new, size, graph, instances, edge_generators(graph))
		except _Stopped:
			self._keep(new, size)
			raise
		self._keep(new, size)

	def _extend_next(self) -> None:
		x, new = self._next_waiting(), _NewLevel()
		size = x.size + 1
		if size not in self._built:
			self._built[size] = Built(self.settings.duplicates)
		try:
			self._extend_one(new, size, x.known, self._built[size])
		except _Stopped:
			self._keep(new, size)
			raise
		self._take()
		self._keep(new, size)
		self._extended += 1
		self._report_within(_NewLevel(), "extended", size)

	def _keep(self, new: _NewLevel, size: int) -> None:
		"""Add the patterns of a step, which all have this size, to the search."""
		if len(self.sizes) == size:
			self.sizes = (*self.sizes, SizeCount(0, 0))
		patterns, instances = self.sizes[size]
		patterns += len(new.ranked)
		instances += sum(x.pattern.num_instances for x in new.ranked)
		sizes = list(self.sizes)
		sizes[size] = SizeCount(patterns, instances)
		self.sizes = tuple(sizes)
		self._next += len(new.ranked)
		if self.settings.extension_graph:
			self._found += [x.pattern for x in new.ranked]
			self._links |= new.links
		if size != self.settings.max_size:
			self._wait(new, size)
		if size not in self._shortlists:
			again = max(RESCORED, self.settings.top_k) if self._scorer.two_stage else 0
			self._shortlists[size] = Shortlist(again, self.settings.top_k)
		for x in new.ranked:
			if not x.pattern.hidden:
				out = self._shortlists[size].add(x, self._again)
				if out is not None:
					self._release(out, size)
			self._release(x.pattern.id, size)

	def _wait(self, new: _NewLevel, size: int) -> None:
		"""Add the patterns of a step to those that wait to be extended."""
		waiting = sorted(
			_Waiting(x.rank, known, size, x.pattern.num_instances)
			for x, known in zip(new.ranked, new.known, strict=True)
		)
		for x in waiting:
			self._numbers.add(x.known.number)
			self._held += x.num_instances
		if self.settings.search == BEST_FIRST:
			for x in waiting:
				heappush(self._waiting, x)
		else:
			self._waiting += reversed(waiting)

	def _next_waiting(self) -> _Waiting:
		return self._waiting[0 if self.settings.search == BEST_FIRST else -1]

	def _take(self) -> None:
		"""Take the next pattern off the waiting ones."""
		if self.settings.search == BEST_FIRST:
			x = heappop(self._waiting)
		else:
			x = self._waiting.pop()
		self._numbers.remove(x.known.number)
		self._held -= x.num_instances
		self._release(x.known.number, x.size)

	def _release(self, number: int, size: int) -> None:
		"""Let go of a pattern's instances if nothing needs them any more."""
		s = self.settings
		wanted = s.save_instances == "all" and (
			s.extension_graph or number in self._shortlists[size]
		)
		if not wanted and number not in self._numbers:
			self._store.discard(number)

	def _report_within(
		self, new: _NewLevel, event: str, size: int, pattern: MinedPattern | None = None
	) -> None:
		"""Tell the ``watch`` function what happened."""
		if self._report is None:
			return
		found = len(new.known)
		if size < len(self.sizes):
			found += self.sizes[size].patterns
		to_extend = self._extended + len(self._waiting)
		if self._report(event, size, found, self._extended, to_extend, pattern):
			raise _Stopped

	# -- what comes next ----------------------------------------------------------

	def next_counts(self) -> list[tuple[int, int, int]]:
		"""The instances that wait to be extended, and the most that extending the next
		pattern can add, each after its numbers of vertices and edges. Those are 0 for
		the waiting ones and for the single vertices and edges."""
		if self._busy:
			raise MiningError(BUSY)
		if not self.sizes:
			count = sum(map(len, self._extender.vertex_labels))
			if self.settings.max_size != 0:
				count += self._extender.count_edges()
			return [(0, 0, count)]
		out = [(0, 0, self._held)]
		if self._waiting:
			known = self._next_waiting().known
			graph = known.graph
			instances = self._store.load(known.number, graph)
			count = self._extender.count(graph, instances)
			out.append((graph.num_vertices, len(graph.edges), count))
		return out

	def skip(self) -> None:
		"""Leave out the next pattern instead of extending it."""
		if self._busy:
			raise MiningError(BUSY)
		self._take()
		self.skipped += 1

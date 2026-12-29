"""Searches that extend one pattern at a time: depth-first, best-first and random.

:class:`OrderedSearch` keeps the patterns that are still to be extended, and
:mod:`~itgm.mining.waiting` says which one is next.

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
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import suppress

from itgm.errors import MiningError
from itgm.graphs import Dataset, Graph
from itgm.mining.hooks import Hooks
from itgm.mining.joined import Joined
from itgm.mining.places import edge_generators
from itgm.mining.result import MinedPattern, SizeCount
from itgm.mining.scoring import RESCORED
from itgm.mining.search import (
	BUSY,
	Built,
	Ranked,
	Report,
	Search,
	_NewLevel,
	_Stopped,
)
from itgm.mining.settings import Settings
from itgm.mining.state import Found, SearchState
from itgm.mining.store import InstanceList, Store
from itgm.mining.waiting import Item, waiting_for

FAILED = "the search failed before, so it cannot go on"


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

	def put(self, first: Ranked, second: Ranked | None) -> None:
		"""Add the next best pattern of another shortlist."""
		self._first.append((first.rank, first.pattern.id))
		self._items[first.pattern.id] = first, second

	def both(self) -> Iterator[tuple[Ranked, Ranked | None]]:
		"""The patterns with both scores, best first by the first one."""
		return (self._items[number] for _, number in self._first)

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
	"""A search that extends one pattern at a time. The arguments are checked already.

	The first :meth:`step` finds the single vertices and edges, or the initial patterns,
	and each other one extends a pattern. Patterns of the settings'
	``max_size`` are not extended. ``sizes`` counts what was found of each size so
	far."""

	def __init__(
		self,
		data: Joined | Dataset,
		settings: Settings,
		hooks: Hooks,
		store: Store,
		start: SearchState | None = None,
		initial: Sequence[Graph] = (),
	) -> None:
		super().__init__(data, settings, hooks, store, initial=initial)
		self._waiting = waiting_for(settings)
		self._needs_links |= self._waiting.needs_children
		self._numbers: set[int] = set()
		"""The IDs of the waiting patterns."""
		self._held = 0
		"""How many instances the waiting patterns have together."""
		self._built: dict[int, Built] = {}
		self._shortlists: dict[int, Shortlist] = {}
		self._found: list[MinedPattern] = []
		self._links: set[tuple[int, int]] = set()
		self._extended = 0
		self._starting = True
		"""Whether the first step is still to be done, or to be finished."""
		self._failed = False
		self.skipped = 0
		"""How many patterns :meth:`skip` left out."""
		self._all: list[Found] | None = [] if store.saves_state else None
		"""Every pattern, by ID, if the search can be resumed."""
		if start is not None and start.sizes:
			self._go_on(start)

	# -- stopping and going on ----------------------------------------------------

	@property
	def state(self) -> SearchState:
		"""What another search needs to go on where this one is."""
		if self._busy:
			raise MiningError(BUSY)
		if self._failed:
			raise MiningError(FAILED)
		assert self._all is not None
		return SearchState(
			uncompressed=self.uncompressed,
			sizes=self.sizes,
			found=self._all,
			waiting=[x.known for x in self._waiting],
			best=[
				[(x.pattern, y and y.pattern) for x, y in self._shortlists[i].both()]
				for i in range(len(self.sizes))
			],
			extended=self._extended,
			skipped=self.skipped,
			walks=self._waiting.walks,
			patterns=self._found,
			links=self.links,
			starting=self._starting,
		)

	def _go_on(self, start: SearchState) -> None:
		found = list(start.found)
		self._scorer.uncompressed = start.uncompressed
		self.sizes, self._all, self._next = start.sizes, found, len(found)
		self._extended, self.skipped = start.extended, start.skipped
		self._starting = start.starting
		self._found, self._links = list(start.patterns), set(start.links)
		items = [
			Item(
				found[known.number].rank,
				known,
				found[known.number].size,
				found[known.number].num_instances,
			)
			for known in start.waiting
		]
		self._waiting.restore(items, found, start.walks)
		self._numbers = {x.number for x in items}
		self._held = sum(x.num_instances for x in items)
		for number, x in enumerate(found):
			self._built_of(x.size).before[x.smallest] = number
		for size, shortlist in enumerate(start.best):
			new = self._shortlists[size] = self._shortlist()
			for first, second in shortlist:
				smallest = found[first.id].smallest
				new.put(Ranked(first, smallest), second and Ranked(second, smallest))

	def _built_of(self, size: int) -> Built:
		if size not in self._built:
			self._built[size] = Built(self.settings.duplicates)
		return self._built[size]

	def _shortlist(self) -> Shortlist:
		again = max(RESCORED, self.settings.top_k) if self._scorer.two_stage else 0
		return Shortlist(again, self.settings.top_k)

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
		return not self._starting and not len(self._waiting)

	# -- searching ----------------------------------------------------------------

	def step(self, report: Report | None = None) -> None:
		"""Extend the next pattern. If the search is stopped inside, what was found is
		kept. If the step fails, the search cannot go on."""
		if self._busy:
			raise MiningError(BUSY)
		if self._failed:
			raise MiningError(FAILED)
		self._busy, self._report, self._failed = True, report, True
		try:
			with suppress(_Stopped):
				if self._starting:
					self._start()
				else:
					self._extend_next()
			self._failed = False
		finally:
			self._busy, self._report = False, None

	def _start(self) -> None:
		"""Find the single vertices and edges, or the initial patterns. If the search
		was stopped while it did that and then resumed, find the rest of them."""
		if self._initial:
			for size in range(self._initial.largest + 1):
				self._add_all(size, ())
				self._initial.forget(size)
		else:
			self._add_all(0, self._extender.single_vertices())
			if self.settings.max_size != 0:
				self._add_all(1, self._extender.single_edges())
		self._starting = False

	def _add_all(self, size: int, found: Iterable[tuple[Graph, InstanceList]]) -> None:
		new, built = _NewLevel(), self._built_of(size)
		try:
			self._add_initial(new, size, built)
			for graph, instances in found:
				if self._extender.key(graph, *instances.row(0)) in built.before:
					continue
				self._add(new, size, graph, instances, edge_generators(graph))
		except _Stopped:
			self._keep(new, size)
			raise
		self._keep(new, size)

	def _extend_next(self) -> None:
		x, new = self._waiting.next, _NewLevel()
		size = x.size + 1
		try:
			self._extend_one(new, size, x.known, self._built_of(size))
		except _Stopped:
			self._keep(new, size)
			raise
		self._take()
		self._keep(new, size, x.number)
		self._extended += 1
		self._report_within(_NewLevel(), "extended", size)

	def _keep(self, new: _NewLevel, size: int, parent: int | None = None) -> None:
		"""Add the patterns of a step, which all have this size, to the search.
		``parent`` is the pattern that was extended, if the step was finished."""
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
		if self._all is not None:
			self._all += [
				Found(
					size,
					p.num_instances,
					p.mdl,
					p.importance,
					x.smallest,
					p.num_graphs,
				)
				for x in new.ranked
				for p in (x.pattern,)
			]
		self._wait(new, size, parent)
		if size not in self._shortlists:
			self._shortlists[size] = self._shortlist()
		for x in new.ranked:
			if not x.pattern.hidden:
				out = self._shortlists[size].add(x, self._again)
				if out is not None:
					self._release(out, size)
			self._release(x.pattern.id, size)

	def _wait(self, new: _NewLevel, size: int, parent: int | None) -> None:
		"""Add the patterns of a step to those that wait to be extended."""
		items = []
		if size != self.settings.max_size:
			items = sorted(
				Item(x.rank, known, size, x.pattern.num_instances)
				for x, known in zip(new.ranked, new.known, strict=True)
			)
		for x in items:
			self._numbers.add(x.number)
			self._held += x.num_instances
		if parent is None:
			children = {x.number for x in items}
		else:
			children = {child for _, child in new.links}
		self._waiting.add(items, parent, children)

	def _take(self) -> Item:
		"""Take the next pattern off the waiting ones."""
		x = self._waiting.take()
		self._numbers.remove(x.number)
		self._held -= x.num_instances
		self._release(x.number, x.size)
		return x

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
		the waiting ones and for the single vertices and edges. Before the first step,
		each initial pattern counts with its own numbers and all its instances."""
		if self._busy:
			raise MiningError(BUSY)
		out = [(0, 0, self._held)] if self.sizes else []
		if self._starting and self._initial:
			for size in range(self._initial.largest + 1):
				out += self._count_initial(size)
			return out
		if self._starting:
			count = sum(map(len, self._extender.vertex_labels))
			if self.settings.max_size != 0:
				count += self._extender.count_edges()
			return [*out, (0, 0, count)]
		if len(self._waiting):
			known = self._waiting.next.known
			graph = known.graph
			instances = self._store.load(known.number, graph)
			count = self._extender.count(graph, instances)
			out.append((graph.num_vertices, len(graph.edges), count))
		return out

	def skip(self) -> None:
		"""Leave out the next pattern instead of extending it."""
		if self._busy:
			raise MiningError(BUSY)
		self._waiting.left_out(self._take().number)
		self.skipped += 1

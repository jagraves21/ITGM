"""Exact searches for the best disjoint set of instances.

:func:`sweep` works in the additive modes (see
:mod:`~itgm.compression.candidates`). It goes through the data's vertices one at
a time. At each vertex it either leaves it out or covers it with an instance
whose other vertices are still free, so every disjoint set is reached exactly
once. Two partial choices can be continued in the same ways when they use the
same vertices among those still to come (the *frontier*), and they then score the
same if their numbers of instances and summed changes also agree, up to the
difference in cost. So only the cheapest of them is kept. Partial choices that
cannot beat a known score even in the best case are dropped.

The work grows with how much the instances overlap, not with the size of the data:
separate groups of overlapping instances have an empty frontier between them.

:func:`enumerate_sets` tries every disjoint set, for the modes in which instances
affect each other's cost.
"""

from __future__ import annotations

from bisect import bisect_left, insort
from collections.abc import Callable, Iterator, Sequence
from itertools import accumulate

from itgm.compression.candidates import Candidates, Key, add
from itgm.compression.instances import Instance

Score = tuple[int | float, int | float]
"""Lower is better; compared as a tuple."""


class LimitReached(Exception):
	"""The search took more steps than allowed."""


class _Steps:
	def __init__(self, limit: int) -> None:
		self.left = limit

	def take(self, n: int = 1) -> None:
		self.left -= n
		if self.left < 0:
			raise LimitReached


def _vertex_order(c: Candidates) -> Iterator[tuple[int, list[int]]]:
	"""The vertices of the instances, each with the instances whose first vertex
	it is. The next vertex is always one that adds the fewest vertices to the
	frontier, among the frontier if it is not empty."""
	near = {
		v: {u for i in at for u in c.instances[i].vertices} for v, at in c.at.items()
	}
	waiting = sorted(near, key=lambda v: (len(near[v]), v), reverse=True)
	done: set[int] = set()
	frontier: set[int] = set()
	while waiting:
		if frontier:
			v = min(frontier, key=lambda v: (len(near[v] - frontier - done), v))
			frontier.remove(v)
		else:
			v = waiting.pop()
			if v in done:
				continue
		first = [i for i in c.at[v] if done.isdisjoint(c.instances[i].vertices)]
		done.add(v)
		frontier |= near[v] - done
		yield v, first


def sweep(
	c: Candidates,
	score: Callable[[int, int | float], Score],
	best: Score,
	limit: int,
) -> list[int] | None:
	"""The instances of a disjoint set that scores below ``best``, and lowest of
	all, or ``None`` if no set scores below ``best``.

	``score(k, length)`` must not decrease with ``length``. Raises
	:class:`LimitReached` after ``limit`` steps (partial choices made and bounds
	computed).
	"""
	steps = _Steps(limit)
	p = c.scheme.pattern.num_vertices
	# The least cost per vertex, to bound the cost of the instances still to come.
	share = {v: min(c.costs[i] for i in at) / p for v, at in c.at.items()}
	shares = sorted(share.values())
	slack = 1e-6  # against rounding in the shares and in theoretical lengths

	slot: dict[int, int] = {}  # the bit of each frontier vertex in the masks
	free: list[int] = []
	State = tuple[int, int, tuple[int, ...]]
	states: dict[State, tuple[int | float, tuple | None]] = {(0, 0, c.zero): (0, None)}

	hint = [0]  # how many more instances last gave a bound below best

	for v, first in _vertex_order(c):
		del shares[bisect_left(shares, share[v])]
		to_come = list(accumulate(shares, initial=0))[::p]
		bit = 1 << slot[v] if v in slot else 0
		options = []
		for i in first:
			mask = 0
			for u in c.instances[i].vertices:
				if u == v:
					continue
				if u not in slot:
					slot[u] = free.pop() if free else len(slot)
				mask |= 1 << slot[u]
			options.append((mask, c.changes[i], c.costs[i], i))
		if bit:
			insort(free, slot.pop(v), key=lambda s: -s)

		# For each count and change: a cost that is surely low enough to keep,
		# and one from which on a partial choice is surely hopeless.
		known: dict[Key, tuple[float, float]] = {}

		def hopeless(
			k: int, change, cost: int | float, known=known, to_come=to_come
		) -> bool:
			keep, drop = known.get((k, change), (-1.0, float("inf")))
			if cost <= keep:
				return False
			if cost >= drop:
				return True
			top = len(to_come) - 1
			first = min(hint[0], top)  # likely to show at once that it is worth keeping
			for more in (first, *range(top, first, -1), *range(first - 1, -1, -1)):
				steps.take()
				least = c.least_graph_length(k, change, more) + to_come[more] - slack
				if score(k + more, least + cost) < best:
					known[k, change] = (cost, drop)
					hint[0] = more
					return False
			known[k, change] = (keep, cost)
			return True

		new: dict[State, tuple[int | float, tuple | None]] = {}
		for (used, k, change), (cost, chosen) in states.items():
			steps.take()
			nexts = [(used & ~bit, k, change, cost, chosen)]
			if not used & bit:
				for mask, d, x, i in options:
					if not used & mask:
						steps.take()
						nexts.append(
							(used | mask, k + 1, add(change, d), cost + x, (chosen, i))
						)
			for used2, k2, change2, cost2, chosen2 in nexts:
				key = (used2, k2, change2)
				old = new.get(key)
				if old is not None and old[0] <= cost2:
					continue
				if not hopeless(k2, change2, cost2):
					new[key] = (cost2, chosen2)
		states = new

	found = None
	for (_, k, change), (cost, chosen) in states.items():
		s = score(k, c.graph_length(k, change) + cost)
		if s < best:
			best, found = s, chosen
			if chosen is None:
				found = ()
	if found is None:
		return None
	out = []
	while found:
		found, i = found
		out.append(i)
	return sorted(out)


def enumerate_sets(instances: Sequence[Instance], limit: int) -> Iterator[list[int]]:
	"""Every disjoint set of instances, the empty one included. Raises
	:class:`LimitReached` after ``limit`` sets."""
	steps = _Steps(limit)
	vertices = [frozenset(x.vertices) for x in instances]

	chosen: list[int] = []
	used: set[int] = set()
	steps.take()
	yield []
	i = 0  # the next instance to try adding
	while True:
		for j in range(i, len(vertices)):
			if used.isdisjoint(vertices[j]):
				chosen.append(j)
				used |= vertices[j]
				steps.take()
				yield chosen.copy()
				break
		else:
			if not chosen:
				return
			j = chosen.pop()
			used -= vertices[j]
		i = j + 1

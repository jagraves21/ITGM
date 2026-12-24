"""Choosing which disjoint instances of a pattern to compress by.

A pattern's instances in a graph often overlap, and compression needs disjoint
ones. :func:`select_instances` picks them, by default so that
:math:`L(D \\mid H)` is as short as possible: an instance that costs more bits than
it saves is left as it is. See "Choosing the Instances" in
docs/theory/compression.md.
"""

from __future__ import annotations

import enum
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import chain

from itgm import _backend
from itgm.codes.config import CodeConfig
from itgm.compression.candidates import Candidates
from itgm.compression.compress import _prepare
from itgm.compression.exact import LimitReached, Score, enumerate_sets, sweep
from itgm.compression.instances import Instance, check_instances, check_shapes
from itgm.compression.length import _data_length
from itgm.compression.scheme import Mode, Scheme
from itgm.errors import CompressionError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType

EXACT_LIMIT = 20_000_000
"""The default ``limit`` of the ``exact`` method, in steps."""
AUTO_LIMIT = 200_000
"""The default ``limit`` of the ``auto`` method's exact search, in steps."""
AUTO_SWAPS_LIMIT = 5_000_000
"""The most steps the ``auto`` method spends on ``swaps``: changes tried, and
instances looked at to fill the room that a change leaves."""
STEPS_PER_SET = 1_000
"""Steps that one set counts for in the modes where every set is measured."""

_PROXY = {
	Mode.COLLAPSING: Mode.NON_COLLAPSING,
	Mode.LOSSLESS_PORTS: Mode.LOSSLESS,
}
"""The additive mode whose lengths guide the heuristics in each other mode."""


class Method(enum.Enum):
	"""How to search for the instances.

	``GREEDY``: take the cheapest instance that overlaps none taken so far, again
	and again. ``SWAPS``: start from ``GREEDY``, then add, drop or exchange
	instances while that improves the result. ``EXACT``: a best set, or an error
	if the search takes too many steps. ``AUTO``: ``EXACT`` if it takes few steps,
	and otherwise what ``SWAPS`` finds in a limited number of steps.
	"""

	GREEDY = "greedy"
	SWAPS = "swaps"
	EXACT = "exact"
	AUTO = "auto"


class Objective(enum.Enum):
	"""What the best set is.

	``LENGTH``: the set with the shortest :math:`L(D \\mid H)`; among equals, the
	one with the most instances. ``SIZE``: the set with the most instances; among
	equals, the one with the shortest :math:`L(D \\mid H)`.
	"""

	LENGTH = "length"
	SIZE = "size"

	def score(self, k: int, length: int | float) -> Score:
		"""The score of ``k`` instances with this length; lower is better."""
		length = round(length, 6)
		return (length, -k) if self is Objective.LENGTH else (-k, length)


@dataclass(frozen=True)
class Selection:
	"""The result of :func:`select_instances`."""

	instances: tuple[Instance, ...]
	"""The chosen instances, which are disjoint, sorted by their vertices."""
	length: int | float
	""":math:`L(D \\mid H)` when compressing by them, in bits."""
	method: Method
	"""The method that found them (never ``AUTO``)."""
	optimal: bool
	"""Whether they are proven to be a best set for the objective."""


def _enum(cls, value, what: str):
	if isinstance(value, cls):
		return value
	try:
		return cls(value)
	except ValueError:
		names = ", ".join(repr(m.value) for m in cls)
		raise CompressionError(
			f"unknown {what} {value!r}; expected one of {names}"
		) from None


def select_instances(
	data: Graph,
	pattern: Graph,
	instances: Iterable[Instance],
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	check: bool = True,
	*,
	method: Method | str = Method.AUTO,
	objective: Objective | str = Objective.LENGTH,
	limit: int | None = None,
) -> Selection:
	"""Choose disjoint ``instances`` of ``pattern`` to compress ``data`` by.

	``instances`` may overlap. Instances with the same vertices and edges count
	once: the one with the shortest length by itself is kept. The result does not
	depend on their order. ``mode``, ``graph_type``, ``config`` and ``theoretical``
	say how :math:`L(D \\mid H)` is measured, as in
	:func:`~itgm.compression.length.compressed_length`.

	``limit`` bounds the steps of the exact search (methods ``exact`` and
	``auto``). When it is reached, ``exact`` raises
	:class:`~itgm.errors.CompressionError` and ``auto`` returns what its ``swaps``
	found, which stops after :data:`AUTO_SWAPS_LIMIT` steps of its own. Steps are
	counted, not timed, so results are repeatable.

	In the ``collapsing`` and ``lossless-ports`` modes instances affect each
	other's cost. The exact search then measures every disjoint set, which is
	practical for about 20 instances, and the heuristics search with the lengths
	of ``non-collapsing`` and ``lossless`` and compare what they find by its real
	length.
	"""
	method = _enum(Method, method, "method")
	objective = _enum(Objective, objective, "objective")
	if limit is None:
		limit = AUTO_LIMIT if method is Method.AUTO else EXACT_LIMIT
	elif isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
		raise CompressionError(f"limit must be an int >= 0, got {limit!r}")
	return _backend.active().select_instances(
		data,
		pattern,
		tuple(instances),
		mode,
		graph_type,
		config or CodeConfig(),
		theoretical,
		check,
		method,
		objective,
		limit,
	)


def _select_instances(
	data: Graph,
	pattern: Graph,
	instances: tuple[Instance, ...],
	mode: Mode | str,
	graph_type: GraphType | None,
	config: CodeConfig,
	theoretical: bool,
	check: bool,
	method: Method,
	objective: Objective,
	limit: int,
) -> Selection:
	"""The pure-Python :func:`select_instances`."""
	scheme, _ = _prepare(data, pattern, (), mode, graph_type, check)
	for i, instance in enumerate(instances):
		try:
			if check:
				check_instances(data, pattern, (instance,), scheme.data_type)
			else:
				check_shapes(data, pattern, (instance,))
		except CompressionError as exc:
			raise CompressionError(f"candidate {i}: {exc}") from None
	instances = _distinct(
		instances, lambda x: _data_length(data, (x,), scheme, config, theoretical)
	)

	if scheme.mode in _PROXY:
		search = _MeasuredSearch(
			data, instances, scheme, config, theoretical, objective
		)
	else:
		search = _AdditiveSearch(
			data, instances, scheme, config, theoretical, objective
		)
	used, optimal = method, False
	if method is Method.GREEDY:
		chosen = search.greedy()
	else:
		chosen = search.swaps(AUTO_SWAPS_LIMIT if method is Method.AUTO else math.inf)
		used = Method.SWAPS
		if method is not Method.SWAPS:
			try:
				chosen = search.exact(chosen, limit)
				used, optimal = Method.EXACT, True
			except LimitReached:
				if method is Method.EXACT:
					raise CompressionError(
						f"the exact search needs more than {limit} steps for "
						f"{len(instances)} instances; raise limit, or use method "
						f"'swaps'"
					) from None
	return Selection(
		tuple(instances[i] for i in chosen), search.length(chosen), used, optimal
	)


def _distinct(
	instances: Sequence[Instance], length: Callable[[Instance], int | float]
) -> list[Instance]:
	"""One instance for each set of vertices and edges, in a fixed order: the one
	with the least ``length`` by itself, since extra labels can cost differently
	when the pattern is laid over the same elements in another way."""
	groups: dict[tuple, list[Instance]] = defaultdict(list)
	for x in sorted(set(instances), key=lambda x: (x.vertices, x.edges)):
		groups[tuple(sorted(x.vertices)), tuple(sorted(x.edges))].append(x)
	return [
		group[0] if len(group) == 1 else min(group, key=length)
		for _, group in sorted(groups.items())
	]


class _AdditiveSearch:
	"""The searches in a mode where the instances' parts of the length add up."""

	def __init__(
		self,
		data: Graph,
		instances: Sequence[Instance],
		scheme: Scheme,
		config: CodeConfig,
		theoretical: bool,
		objective: Objective,
	) -> None:
		self.c = Candidates(data, instances, scheme, config, theoretical)
		self.objective = objective

	def length(self, chosen: Iterable[int]) -> int | float:
		return self.c.length(chosen)

	def score(self, chosen: Sequence[int]) -> Score:
		return self.objective.score(len(chosen), self.c.length(chosen))

	def order(self) -> list[int]:
		"""The instances, those to try first at the front."""
		c = self.c
		alone = [
			c.graph_length(1, change) + cost
			for change, cost in zip(c.changes, c.costs, strict=True)
		]
		if self.objective is Objective.SIZE:
			return sorted(range(len(alone)), key=lambda i: (c.overlaps[i], alone[i], i))
		return sorted(range(len(alone)), key=lambda i: (alone[i], c.overlaps[i], i))

	def greedy(self) -> list[int]:
		"""Take every instance in :meth:`order` that is disjoint from those taken,
		and return the best of the sets reached on the way (and the empty one)."""
		c = self.c
		used: set[int] = set()
		taken: list[int] = []
		k, change, cost = c.total(())
		best, size = self.objective.score(0, c.graph_length(k, change)), 0
		for i in self.order():
			vertices = c.instances[i].vertices
			if not used.isdisjoint(vertices):
				continue
			used.update(vertices)
			taken.append(i)
			k, change, cost = c.total_with((k, change, cost), (), (i,))
			score = self.objective.score(k, c.graph_length(k, change) + cost)
			if score <= best:
				best, size = score, k
		return sorted(taken[:size])

	def swaps(self, limit: float = math.inf) -> list[int]:
		"""Improve :meth:`greedy`'s set until no single change does.

		A change adds an instance, removes the one or two it overlaps, and adds
		further instances in the room this leaves while each one helps; or it
		drops an instance. Each change tried is a step, and so is each instance
		looked at to fill the room. After ``limit`` steps, the best set so far is
		returned.
		"""
		c = self.c
		order = self.order()
		rank = {i: r for r, i in enumerate(order)}
		chosen = set(self.greedy())
		owner = {v: i for i in chosen for v in c.instances[i].vertices}
		state = c.total(chosen)

		def score(state) -> Score:
			k, change, cost = state
			return self.objective.score(k, c.graph_length(k, change) + cost)

		current = score(state)
		steps = 0
		improved = True
		while improved:
			improved = False
			for i in order:
				if steps >= limit:
					return sorted(chosen)
				steps += 1
				if i in chosen:
					new, out, into = c.total_with(state, (i,), ()), {i}, []
				else:
					vertices = c.instances[i].vertices
					out = {owner[v] for v in vertices if v in owner}
					if len(out) > 2:
						continue
					new, into = c.total_with(state, out, (i,)), [i]
					if out:
						new, into, looked = self._refill(
							new, out, into, owner, rank, score
						)
						steps += looked
				if score(new) < current:
					for j in out:
						for v in c.instances[j].vertices:
							del owner[v]
					for j in into:
						for v in c.instances[j].vertices:
							owner[v] = j
					chosen = (chosen - out) | set(into)
					state, current, improved = new, score(new), True
		return sorted(chosen)

	def _refill(self, state, out, into, owner, rank, score: Callable):
		"""Add instances at the vertices that removing ``out`` freed. Also returns
		how many were looked at."""
		c = self.c
		taken = set(c.instances[into[0]].vertices)
		freed = {v for j in out for v in c.instances[j].vertices} - taken
		near = {j for v in freed for j in c.at[v]} - out
		best = score(state)
		for j in sorted(near, key=rank.__getitem__):
			vertices = c.instances[j].vertices
			if any(v in taken or owner.get(v, -1) not in (-1, *out) for v in vertices):
				continue
			new = c.total_with(state, (), (j,))
			if (s := score(new)) < best:
				state, best = new, s
				into.append(j)
				taken.update(vertices)
		return state, into, len(near)

	def exact(self, start: list[int], limit: int) -> list[int]:
		"""A best set, given a set to beat."""
		found = sweep(self.c, self.objective.score, self.score(start), limit)
		return start if found is None else found


class _MeasuredSearch:
	"""The searches in a mode where only whole sets can be measured."""

	def __init__(
		self,
		data: Graph,
		instances: Sequence[Instance],
		scheme: Scheme,
		config: CodeConfig,
		theoretical: bool,
		objective: Objective,
	) -> None:
		self.data, self.instances, self.scheme = data, instances, scheme
		self.config, self.theoretical = config, theoretical
		self.objective = objective
		proxy = Scheme.of(
			scheme.pattern,
			scheme.data_type,
			scheme.alphabets,
			_PROXY[scheme.mode],
			scheme.content,
		)
		self.proxy = _AdditiveSearch(
			data, instances, proxy, config, theoretical, objective
		)

	def length(self, chosen: Iterable[int]) -> int | float:
		chosen = tuple(self.instances[i] for i in chosen)
		return _data_length(
			self.data, chosen, self.scheme, self.config, self.theoretical
		)

	def score(self, chosen: Sequence[int]) -> Score:
		return self.objective.score(len(chosen), self.length(chosen))

	def greedy(self) -> list[int]:
		return min([], self.proxy.greedy(), key=self.score)

	def swaps(self, limit: float = math.inf) -> list[int]:
		return min([], self.proxy.greedy(), self.proxy.swaps(limit), key=self.score)

	def exact(self, start: list[int], limit: int) -> list[int]:
		limit //= STEPS_PER_SET
		for _ in enumerate_sets(self.instances, limit):
			pass  # reaches the limit, if there are too many, before measuring any
		sets = enumerate_sets(self.instances, limit)
		return min(chain([start], sets), key=self.score)

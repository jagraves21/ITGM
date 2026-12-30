"""Branch and bound: leaving out patterns that cannot lead to one of the best.

:class:`Bound` works out a number that :math:`L(Q) + L(D \\mid Q)` cannot go below for
any pattern ``Q`` that contains a given one and is not larger than ``max_size``;
``docs/theory/mining.md`` says why. :class:`BoundedSearch` is a breadth-first search
that leaves out the patterns for which this number is worse than the scores of ``top_k``
patterns that it knows already. A beam search finds the first of those.

The bound is for the lossless mode and for a single undirected graph without hyperedges,
loops or parallel edges, whose vertices and edges have at most one label each.
"""

from __future__ import annotations

import math
from bisect import insort
from collections.abc import Iterator, Sequence
from dataclasses import replace
from math import comb

from itgm.codes import COUNT_CODES, INTEGER_CODES
from itgm.codes.components import GraphStats
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.codes.integers import ceil_lg
from itgm.codes.subsets import lg_binomial
from itgm.compression import Method, Mode
from itgm.compression.header import content_type, header_length
from itgm.compression.scheme import Scheme
from itgm.errors import MiningError
from itgm.graphs import Dataset
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Part
from itgm.mining.extend import Extension, Parent
from itgm.mining.hooks import Hooks
from itgm.mining.joined import Joined
from itgm.mining.scoring import TWO_STAGE, scorer
from itgm.mining.search import Built, Ranked, Search, _NewLevel
from itgm.mining.settings import BEAM, BEAM_WIDTH, BRANCH_AND_BOUND, Settings
from itgm.mining.state import Known
from itgm.mining.store import InstanceList, MemoryStore, Store

MOST_STEPS = 500_000
"""The most steps that :func:`inner_edges` takes to list the sets of one size."""

HUBS = 40
"""How many vertices with many instances :func:`hubs` looks for, one after another."""

SLACK = 1e-6
"""What a bound may be above the threshold, because of rounding."""


def check_data(data: Dataset) -> None:
	"""Raise if the bound does not hold for the data."""
	wrong = ""
	t = data.minimal_type()
	if not data.is_single:
		wrong = "a collection of graphs"
	elif t.directedness is not Directedness.UNDIRECTED:
		wrong = "directed edges"
	elif t.hyper:
		wrong = "hyperedges"
	elif t.loops:
		wrong = "loops"
	elif t.multi:
		wrong = "parallel edges"
	elif any(t.labeling(part) is Labeling.MULTI for part in Part):
		wrong = "several labels on one vertex or edge"
	if wrong:
		raise MiningError(f"a {BRANCH_AND_BOUND} search cannot handle {wrong}")


def inner_edges(near: Sequence[frozenset[int]], largest: int) -> list[list[int]]:
	"""``out[p][v]``: no connected set of ``p`` vertices that contains ``v`` has more
	edges inside, for ``p`` from 2 to ``largest``. ``near`` has the neighbors of each
	vertex.

	The sets are listed as long as that takes few steps, which gives the exact numbers.
	For larger sets, an edge inside a set of ``p`` vertices is also inside ``p - 2`` of
	the ``p`` sets that lack one of them. So the edges of those sets add up to ``p - 2``
	times those of the whole set.
	"""
	n = len(near)
	out = [[0] * n for _ in range(largest + 1)]
	sets = {frozenset((v,)): 0 for v in range(n)}
	p = 1
	while p < largest and sum(len(near[v]) for s in sets for v in s) <= MOST_STEPS:
		p += 1
		larger: dict[frozenset[int], int] = {}
		for s, inside in sets.items():
			for v in frozenset().union(*[near[v] for v in s]) - s:
				grown = s | {v}
				if grown not in larger:
					larger[grown] = inside + len(near[v] & s)
		sets, most = larger, out[p]
		for s, inside in sets.items():
			for v in s:
				if inside > most[v]:
					most[v] = inside
	if p == 1 and largest >= 2:
		p, out[2] = 2, [min(len(x), 1) for x in near]
	# The most edges inside any set of so many vertices, connected or not.
	free = [0] * (largest + 1)
	for a in range(2, largest + 1):
		if a > p:
			for v in range(n):
				# Those of a set of a - 1 vertices with v, whose part with v has b.
				with_v = max(out[b][v] + free[a - 1 - b] for b in range(1, a))
				total = (a - 1) * with_v + free[a - 1]
				out[a][v] = min(total // (a - 2), comb(a, 2))
		apart = max(free[b] + free[a - b] for b in range(1, a))
		free[a] = max(apart, max(out[a], default=0))
	return out


def hubs(rows: Sequence[Sequence[int]]) -> list[int]:
	"""One vertex of each instance, so that many instances have the same one."""
	at: dict[int, list[int]] = {}
	for i, row in enumerate(rows):
		for v in row:
			at.setdefault(v, []).append(i)
	count = {v: len(members) for v, members in at.items()}
	out = [-1] * len(rows)
	left = len(rows)
	for _ in range(HUBS):
		if not left:
			break
		hub = min(count, key=lambda v: (-count[v], v))
		for i in at[hub]:
			if out[i] < 0:
				out[i] = hub
				left -= 1
				for v in rows[i]:
					count[v] -= 1
	for i, row in enumerate(rows):
		if out[i] < 0:
			out[i] = max(row, key=count.__getitem__)
	return out


class _Costs:
	"""What a pattern with ``p`` vertices and ``q`` edges costs, whatever it looks like.

	``base[k]`` is the least that L(Q) + L(D | Q) can be with ``k`` instances, without
	what the edges at their vertices add: ``end`` for each end of an edge that leaves an
	instance, and at least ``loop``, which can be negative, for each other edge between
	two vertices of an instance.
	"""

	def __init__(self, base: list[int | float], end: int | float, loop: float) -> None:
		self.base, self.end, self.loop = base, end, loop


class Bound:
	"""Says which patterns can lead to one whose score is at most :attr:`threshold`.

	``data`` must pass :func:`check_data`. If a ``graph_type`` is given, it must be
	viewed as a graph of that type already, as :class:`~itgm.mining.miner.Miner` does.
	"""

	def __init__(
		self,
		data: Graph,
		max_size: int,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
	) -> None:
		self.threshold: int | float = math.inf
		self._data, self._max_size = data, max_size
		self._type = data.minimal_type() if graph_type is None else graph_type
		self._config, self._theoretical = config or CodeConfig(), theoretical
		content = content_type(data, self._type)
		scheme = Scheme.of(data, self._type, data.alphabets, Mode.LOSSLESS, content)
		self._plain = GraphCode(self._type, data.alphabets, self._config)
		self._code = GraphCode(
			scheme.compressed_type, scheme.compressed_alphabets, self._config
		)
		self._header = header_length(self._type, ports=False)
		near: list[set[int]] = [set() for _ in range(data.num_vertices)]
		for e in data.edges:
			u, v = e.vertices
			near[u].add(v)
			near[v].add(u)
		self._near = [frozenset(x) for x in near]
		self._degrees = [len(x) for x in near]
		self._inner = inner_edges(self._near, max_size + 1)
		self._lowest = [0]
		"""The sums of the smallest degrees that are not 0."""
		for d in sorted(d for d in self._degrees if d):
			self._lowest.append(self._lowest[-1] + d)
		self._costs: dict[tuple[int, int], _Costs] = {}

	def _stats(self, n: int, m: int, labeled: bool) -> GraphStats:
		edges = int(self._type.undirected_labeling is not Labeling.NONE)
		return GraphStats(
			num_vertices=n,
			num_undirected=m,
			num_directed=0,
			ones_plus=2 * m,
			ones_minus=0,
			label_sizes={
				Part.VERTEX: ((int(labeled), n),),
				Part.UNDIRECTED: ((edges, m),) if m else (),
				Part.DIRECTED: (),
			},
		)

	def _costs_of(self, p: int, q: int) -> _Costs:
		if (p, q) not in self._costs:
			self._costs[p, q] = self._work_out(p, q)
		return self._costs[p, q]

	def _work_out(self, p: int, q: int) -> _Costs:
		data, code, config = self._data, self._code, self._config
		theoretical = self._theoretical
		context = code._context
		others = [c for c in code.components if c.name != "I+"]
		labeled = self._type.vertex_labeling is not Labeling.NONE
		plain = self._plain.length_of(self._stats(p, q, labeled), theoretical)
		pairs = comb(p, 2)
		lg = math.log2 if theoretical else ceil_lg
		most = max(0, max(self._inner[p]) - q)
		# ITGM's own ways to write the number of 1s never take less for a larger one.
		known = config.count_code in COUNT_CODES
		known = known and config.integer_code in INTEGER_CODES
		base: list[int | float] = [math.inf]
		saved = 0.0
		for k in range(1, min(data.num_vertices // p, len(data.edges) // q) + 1):
			n, m = data.num_vertices - k * p + k, len(data.edges) - k * q
			stats = self._stats(n, m, True)
			total = self._header + plain
			total += sum(c.length(stats, context, theoretical) for c in others)
			loops = min(k * most, m)
			if m:
				# A loop has a single 1. The bits for the places of the 1s are concave
				# in their number, so however many loops there are, each saves at most
				# what they save on average when there are as many as possible.
				# With a single vertex left, all edges are loops.
				ones = min(n, 2) * m
				fewest = min(ones, 2 * m - loops)
				places = lg_binomial(n * m, ones)
				if loops:
					fewer = lg_binomial(n * m, fewest)
					saved = max(saved, (places - fewer) / loops)
				if known:
					total += config.count_code.length(fewest, n, m, config.integer_code)
				total += places
			base.append(total)
		return _Costs(base, lg(p), lg(pairs) - saved)

	def allows(
		self, p: int, q: int, rows: Sequence[Sequence[int]], larger: bool = False
	) -> bool:
		"""Whether a pattern with ``p`` vertices and ``q`` edges, or a larger one that
		contains it, may have a score of at most :attr:`threshold`. With ``larger``,
		only the larger ones count. ``rows`` are the data vertices of all its instances,
		in the order of the pattern's; an instance may be there more than once."""
		near = self._near
		degrees = [sum([self._degrees[v] for v in row]) for row in rows]
		inside = [
			sum([len(near[v].intersection(row)) for v in row]) // 2 for row in rows
		]
		groups: list[Sequence[int]] = []
		for q2 in range(q + larger, self._max_size + 1):
			for p2 in range(p, min(p + q2 - q, q2 + 1) + 1):
				if q2 <= comb(p2, 2) and self._may_reach(
					p2, q2, p2 - p, rows, degrees, inside, groups
				):
					return True
		return False

	def _may_reach(
		self,
		p: int,
		q: int,
		new: int,
		rows: Sequence[Sequence[int]],
		degrees: list[int],
		inside: list[int],
		groups: list[Sequence[int]],
	) -> bool:
		"""The same for the patterns with ``p`` vertices, ``new`` of them new, and ``q``
		edges. ``groups`` is filled when it is first needed."""
		costs = self._costs_of(p, q)
		end, loop, inner = costs.end, costs.loop, self._inner[p]
		weights: list[float] = []
		kept: list[int] = []
		for i, row in enumerate(rows):
			# How many edges the grown instance can have inside: the cost is linear in
			# this number, so it is smallest at one of its limits.
			least = most = inside[i]
			if new:
				least, most = max(q, least), min([inner[v] for v in row])
			if most >= q:
				d = degrees[i]
				weights.append(
					min(
						end * (d - 2 * most) + loop * (most - q),
						end * (d - 2 * least) + loop * (least - q),
					)
				)
				kept.append(i)
		limit, lowest = self.threshold + SLACK, self._lowest
		last = len(lowest) - 1
		left = [
			(k, limit - base - end * lowest[min(k * new, last)])
			for k, base in enumerate(costs.base[: len(weights) + 1])
			if k
		]
		left = _affordable(left, weights)
		if not left:
			return False
		if not groups:
			groups.append(hubs(rows))
			groups.extend(zip(*rows, strict=True))
		for group in groups:
			# Disjoint instances are in different groups.
			lightest: dict[int, float] = {}
			for i, w in zip(kept, weights, strict=True):
				g = group[i]
				if g not in lightest or w < lightest[g]:
					lightest[g] = w
			left = _affordable(left, list(lightest.values()))
			if not left:
				return False
		return True


def _affordable(
	left: list[tuple[int, float]], weights: list[float]
) -> list[tuple[int, float]]:
	"""Those numbers ``k`` for which the ``k`` smallest weights add up to no more than
	what goes with them."""
	weights = sorted(weights)
	out, total, taken = [], 0.0, 0
	for k, most in left:
		if k > len(weights):
			break
		while taken < k:
			total += weights[taken]
			taken += 1
		if total <= most:
			out.append((k, most))
	return out


class BoundedSearch(Search):
	"""A branch and bound search; see :class:`~itgm.mining.search.Search`.

	A pattern is only scored if it may be among the best or lead to one that is, so
	``"two-stage"`` selection scores all of them with ``auto``."""

	def __init__(
		self,
		data: Joined | Dataset,
		settings: Settings,
		hooks: Hooks,
		store: Store,
		start: None = None,
		initial: Sequence[Graph] = (),
	) -> None:
		super().__init__(data, settings, hooks, store, start, initial)
		self._given = initial
		selection = settings.selection
		if selection == TWO_STAGE:
			selection = Method.AUTO.value
			self._scorer = scorer(
				self._data,
				settings.mode,
				settings.graph_type,
				settings.config,
				settings.theoretical,
				selection,
			)
		if selection == Method.EXACT.value:
			# The beam search can meet patterns that take too long.
			selection = Method.AUTO.value
		self._beam = replace(
			settings, search=BEAM, beam_width=BEAM_WIDTH, selection=selection
		)
		self._bound: Bound | None = None
		self._found: list[int | float] = []
		"""The best scores of the patterns found so far."""

	def _begin(self) -> Bound:
		"""Search with a beam for the first threshold."""
		settings = self.settings
		beam = Search(self._data, self._beam, Hooks(), MemoryStore(), None, self._given)
		while len(beam.sizes) <= settings.max_size and not beam.exhausted:
			beam.step()
		bound = Bound(
			self._data.graph,
			settings.max_size,
			settings.graph_type,
			settings.config,
			settings.theoretical,
		)
		best = beam.best
		# Only patterns that save bits are among the best.
		bound.threshold = (
			best[-1].mdl if len(best) == settings.top_k else self.uncompressed
		)
		return bound

	def _step(self) -> None:
		if self._bound is None:
			self._bound = self._begin()
		super()._step()

	def _extend_one(
		self, new: _NewLevel, size: int, known: Known, built: Built
	) -> None:
		p, q = known.graph.num_vertices, len(known.graph.edges)
		if q:
			rows = [x for x, _ in self._store.load(known.number, known.graph).rows()]
			if not self._bound.allows(p, q, rows, larger=True):
				return
		super()._extend_one(new, size, known, built)

	def _extensions(self, parent: Parent) -> Iterator[Extension]:
		p, q = parent.size, len(parent.graph.edges) + 1
		for extension in super()._extensions(parent):
			rows = extension.vertices()
			if self._bound.allows(p + len(extension.place[2]), q, rows):
				yield extension

	def _add(
		self, new: _NewLevel, size: int, graph: Graph, instances: InstanceList, *rest
	) -> int | None:
		number = super()._add(new, size, graph, instances, *rest)
		if number is not None:
			self._lower(new.ranked[-1])
		return number

	def _lower(self, x: Ranked) -> None:
		"""Lower the threshold if ``x`` is among the best patterns so far."""
		insort(self._found, x.pattern.mdl)
		del self._found[self.settings.top_k :]
		if len(self._found) == self.settings.top_k:
			self._bound.threshold = min(self._bound.threshold, self._found[-1])

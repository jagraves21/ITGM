"""The candidate instances of one selection, and fast lengths for sets of them.

In the ``lossless`` and ``non-collapsing`` modes, each instance changes the
compressed graph's counts and the attachments' length by amounts that do not
depend on the other instances chosen, even when an edge joins two of them. So
:math:`L(D \\mid H)` of a set follows from sums over its instances:

    length = graph code length(sum of the count changes) + sum of the costs

:class:`Candidates` computes each instance's part once. The counts of vertices and
edges change by the same amount for every instance, so they follow from how many
are chosen; only the counts that differ between instances (the ones of the
incidence matrices and, in multi-labeled parts, the label-set sizes) are summed,
as the instance's *change* vector.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence

from itgm.codes.components import (
	GraphStats,
	MinusMatrix,
	MultiLabels,
	PlusMatrix,
)
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.codes.integers import ceil_lg
from itgm.codes.subsets import ceil_lg_binomial, lg_binomial
from itgm.compression.header import header_length
from itgm.compression.instances import Instance
from itgm.compression.length import _attachments_length, _compressed_stats
from itgm.compression.scheme import Mode, Scheme
from itgm.graphs.graph import Graph
from itgm.graphs.labels import Part

Change = tuple[int, ...]
Key = tuple[int, Change]
"""``(how many instances, the sum of their change vectors)``."""
Total = tuple[int, Change, int | float]
"""A :data:`Key` with the summed cost."""

_ONES = ("plus", "minus")


def _flat(stats: GraphStats) -> dict[object, int]:
	"""The counts that can differ between instances, by name."""
	out: dict[object, int] = {"plus": stats.ones_plus, "minus": stats.ones_minus}
	for part, pairs in stats.label_sizes.items():
		for size, count in pairs:
			out[part, size] = count
	return out


class Candidates:
	"""Instances to choose from, in an additive mode, with their parts of the
	length. Instances are referred to by their index in ``instances``."""

	def __init__(
		self,
		data: Graph,
		instances: Sequence[Instance],
		scheme: Scheme,
		config: CodeConfig,
		theoretical: bool,
	) -> None:
		if scheme.mode not in (Mode.LOSSLESS, Mode.NON_COLLAPSING):
			raise ValueError(f"{scheme.mode.value} lengths are not additive")
		self.instances = instances
		self.scheme = scheme
		self.theoretical = theoretical
		self.code = GraphCode(
			scheme.compressed_type, scheme.compressed_alphabets, config
		)
		self.header = (
			header_length(scheme.data_type, ports=False) if scheme.mode.lossless else 0
		)
		base, _, _ = _compressed_stats(data, (), scheme)
		self._base = base
		self._base_flat = _flat(base)
		changes: list[dict[object, int]] = []
		self.costs: list[int | float] = []
		"""The bits of each instance's attachments (0 in ``non-collapsing``)."""
		lossless = scheme.mode is Mode.LOSSLESS
		for instance in instances:
			stats, _, rw = _compressed_stats(data, (instance,), scheme)
			after = _flat(stats)
			changes.append(
				{
					name: d
					for name in {**self._base_flat, **after}
					if (d := after.get(name, 0) - self._base_flat.get(name, 0))
				}
			)
			self.costs.append(
				_attachments_length(scheme, rw, 1, theoretical) if lossless else 0
			)
		names = sorted({name for c in changes for name in c}, key=str)
		rows = [[c.get(name, 0) for c in changes] for name in names]
		self._same = {
			n: r[0] for n, r in zip(names, rows, strict=True) if len({*r}) < 2
		}
		self._names = [n for n in names if n not in self._same]
		self.changes: list[Change] = [
			tuple(c.get(name, 0) for name in self._names) for c in changes
		]
		self.zero: Change = (0,) * len(self._names)

		p = scheme.pattern
		self._per_instance = (
			1 - p.num_vertices,
			-len(p.undirected_edges()),
			-len(p.directed_edges()),
		)
		self._lengths: dict[Key, int | float] = {}
		self.at: dict[int, list[int]] = defaultdict(list)
		"""The instances at each data vertex, in order."""
		for i, instance in enumerate(instances):
			for v in instance.vertices:
				self.at[v].append(i)
		self.overlaps = [sum(len(self.at[v]) for v in x.vertices) for x in instances]
		self._bounds: _Bounds | None = None

	# -- lengths ------------------------------------------------------------------

	def stats(self, k: int, change: Change) -> GraphStats:
		"""The compressed graph's counts for ``k`` instances whose change vectors
		add up to ``change``."""
		counts = dict(self._base_flat)
		for name, d in self._same.items():
			counts[name] = counts.get(name, 0) + k * d
		for name, d in zip(self._names, change, strict=True):
			counts[name] = counts.get(name, 0) + d
		sizes: dict[Part, list[tuple[int, int]]] = {part: [] for part in Part}
		for name, count in counts.items():
			if name not in _ONES and count:
				sizes[name[0]].append((name[1], count))
		dv, du, dd = self._per_instance
		return GraphStats(
			num_vertices=self._base.num_vertices + k * dv,
			num_undirected=self._base.num_undirected + k * du,
			num_directed=self._base.num_directed + k * dd,
			ones_plus=counts["plus"],
			ones_minus=counts["minus"],
			label_sizes={part: tuple(sorted(s)) for part, s in sizes.items()},
		)

	def graph_length(self, k: int, change: Change) -> int | float:
		"""The header and the compressed graph's codeword, in bits."""
		key = (k, change)
		length = self._lengths.get(key)
		if length is None:
			length = self.header + self.code.length_of(
				self.stats(k, change), self.theoretical
			)
			self._lengths[key] = length
		return length

	def total(self, chosen: Iterable[int]) -> Total:
		"""``(k, summed change, summed cost)`` of disjoint instances."""
		return self.total_with((0, self.zero, 0), (), chosen)

	def total_with(
		self, total: Total, out: Iterable[int], into: Iterable[int]
	) -> Total:
		"""A :meth:`total` after removing and adding instances."""
		k, change, cost = total
		for i in out:
			k, cost = k - 1, cost - self.costs[i]
			change = add(change, tuple(-x for x in self.changes[i]))
		for i in into:
			k, change, cost = k + 1, add(change, self.changes[i]), cost + self.costs[i]
		return k, change, cost

	def length(self, chosen: Iterable[int]) -> int | float:
		""":math:`L(D \\mid H)` when compressing by the ``chosen`` instances."""
		k, change, cost = self.total(chosen)
		return self.graph_length(k, change) + cost

	# -- a lower bound -------------------------------------------------------------

	def least_graph_length(self, k: int, change: Change, more: int) -> int | float:
		"""No more than :meth:`graph_length` after adding any ``more`` instances to
		``k`` instances with this summed ``change`` (infinite if there is no room)."""
		if self._bounds is None:
			self._bounds = _Bounds(self)
		return self._bounds.least(k, change, more)


class _Bounds:
	"""Lower bounds for :meth:`Candidates.least_graph_length`.

	Each further instance moves every count by at least its smallest and at most
	its largest change, so after ``more`` of them each count lies in a known
	interval. The code's components are bounded one by one:

	* the vertex count, edge counts and single labels are known exactly;
	* a matrix's count of ones is sent in a length that does not decrease with it,
	  and :math:`\\lg \\binom{N}{x}` rises and then falls in ``x``, so its smallest
	  value on an interval is at one of the two ends;
	* the label sets of a multi-labeled part cost at least their subset codes, less
	  the most that ``more`` instances can remove, with the set sizes sent in as
	  many bits as the elements that no instance can remove need.
	"""

	def __init__(self, c: Candidates) -> None:
		self.c = c
		cols = list(zip(*c.changes, strict=True))
		self.low = [min(col) for col in cols]
		self.high = [max(col) for col in cols]
		self.index = {name: j for j, name in enumerate(c._names)}
		self.matrices: dict[tuple, int | float] = {}
		self.fixed: dict[int, int | float] = {}
		self.multi = [
			self._multi_part(comp)
			for comp in c.code.components
			if isinstance(comp, MultiLabels)
		]

	def _rank(self, n: int, k: int) -> int | float:
		return lg_binomial(n, k) if self.c.theoretical else ceil_lg_binomial(n, k)

	def least(self, k: int, change: Change, more: int) -> int | float:
		c = self.c
		k2 = k + more
		dv, du, dd = c._per_instance
		n = c._base.num_vertices + k2 * dv
		nu = c._base.num_undirected + k2 * du
		nd = c._base.num_directed + k2 * dd
		if n < 1 or nu < 0 or nd < 0:
			return float("inf")
		fixed = self.fixed.get(k2)
		if fixed is None:
			fixed = c.header
			counts = GraphStats(n, nu, nd, 0, 0, {part: () for part in Part})
			for comp in c.code.components:
				if not isinstance(comp, (PlusMatrix, MinusMatrix, MultiLabels)):
					fixed += comp.length(counts, c.code._context, c.theoretical)
			self.fixed[k2] = fixed
		total = fixed
		for comp in c.code.components:
			if isinstance(comp, PlusMatrix):
				total += self._matrix("plus", n, nu + nd, k, change, more)
			elif isinstance(comp, MinusMatrix):
				total += self._matrix("minus", n, nd, k, change, more)
		for part in self.multi:
			total += self._labels(part, {"v": n, "u": nu, "d": nd}, k, change, more)
		return total

	def _interval(self, name, k: int, change: Change, more: int) -> tuple[int, int]:
		c = self.c
		start = c._base_flat.get(name, 0)
		j = self.index.get(name)
		if j is None:
			x = start + (k + more) * c._same.get(name, 0)
			return x, x
		x = start + change[j]
		return x + more * self.low[j], x + more * self.high[j]

	def _matrix(
		self, name: str, m: int, n: int, k: int, change: Change, more: int
	) -> int | float:
		if n == 0:
			return 0
		lo, hi = self._interval(name, k, change, more)
		lo, hi = max(lo, n), min(hi, m * n)  # every column has a one
		if lo > hi:
			return float("inf")
		key = (m, n, lo, hi)
		length = self.matrices.get(key)
		if length is None:
			config = self.c.code.config
			length = config.count_code.length(lo, m, n, config.integer_code)
			length += min(self._rank(m * n, lo), self._rank(m * n, hi))
			self.matrices[key] = length
		return length

	def _multi_part(self, comp: MultiLabels) -> tuple:
		c, part = self.c, comp.part
		alphabet = c.code.alphabets.size(part)
		names = {n for n in (*c._base_flat, *c._same, *c._names) if n not in _ONES}
		ranks = {n: self._rank(alphabet, n[1]) for n in names if n[0] is part}
		# Elements that some instance removes may all go; the others stay.
		removable: dict[object, int] = defaultdict(int)
		for name in ranks:
			per = -min(self.low[self.index[name]], 0) if name in self.index else 0
			per = max(per, -min(c._same.get(name, 0), 0))
			removable[name] = per * len(c.instances)
		stays = [n[1] for n in ranks if c._base_flat.get(n, 0) > removable[n]]
		bits = ceil_lg(max(stays, default=1))
		# The most one more instance can take off the subset codes.
		most = max(
			-sum(
				ranks[name] * d
				for name, d in zip(c._names, change, strict=True)
				if name in ranks
			)
			for change in c.changes
		)
		return part, ranks, bits, most, c.code.config.integer_code.length(bits + 1)

	def _labels(self, part, counts, k: int, change: Change, more: int) -> int | float:
		kind, ranks, bits, most, bits_length = part
		c = self.c
		ranked: int | float = 0
		for name, rank in ranks.items():
			count = c._base_flat.get(name, 0)
			j = self.index.get(name)
			if j is None:
				count += (k + more) * c._same.get(name, 0)
			else:
				count += change[j]
			ranked += count * rank
		n = counts[{Part.VERTEX: "v", Part.UNDIRECTED: "u", Part.DIRECTED: "d"}[kind]]
		return bits_length + n * bits + max(0, ranked - more * most)


def add(a: Change, b: Change) -> Change:
	"""The sum of two change vectors."""
	if len(a) == 1:
		return (a[0] + b[0],)
	return tuple(x + y for x, y in zip(a, b, strict=True))

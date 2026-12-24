"""Scoring patterns, and the minimum number of disjoint instances.

A pattern's score is :math:`L(H) + L(D \\mid H)`, with the disjoint instances that
:func:`~itgm.compression.select.select_instances` chooses.
"""

from __future__ import annotations

from collections.abc import Sequence

from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.compression import Method, Mode, Objective, Selection, select_instances
from itgm.errors import MiningError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.mining.store import InstanceList

TWO_STAGE = "two-stage"
SELECTIONS = (TWO_STAGE, *(method.value for method in Method))
"""How to choose the instances that score a pattern. ``"two-stage"`` uses
``greedy`` for every pattern and then ``auto`` for the best of each size; the
others use one :class:`~itgm.compression.select.Method` for all."""

RESCORED = 10
"""How many patterns of each size ``"two-stage"`` scores again, unless the search
returns more patterns than this."""

MINIMUM_LIMIT = 200_000
"""The steps the exact search for a minimum of 3 or more disjoint instances may
take before the pattern is kept without an answer."""


class Scorer:
	"""Scores the patterns of one data graph, all in the same way."""

	def __init__(
		self,
		data: Graph,
		mode: Mode | str = Mode.LOSSLESS,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
		selection: str = TWO_STAGE,
	) -> None:
		if selection not in SELECTIONS:
			raise MiningError(
				f"unknown selection {selection!r}; expected one of {SELECTIONS}"
			)
		self.data = data
		self.mode = Mode.of(mode)
		self.graph_type = data.minimal_type() if graph_type is None else graph_type
		self.config = config or CodeConfig()
		self.theoretical = theoretical
		self.two_stage = selection == TWO_STAGE
		self.method = Method.GREEDY if self.two_stage else Method(selection)
		self._code = GraphCode(self.graph_type, data.alphabets, self.config)
		self.uncompressed = self._code.length(data, theoretical)
		"""L(D)"""

	def pattern_length(self, pattern: Graph) -> int | float:
		"""L(H)"""
		return self._code.length(pattern, self.theoretical)

	def select(
		self, pattern: Graph, instances: InstanceList, method: Method | None = None
	) -> Selection:
		"""The instances to compress by, and L(D | H). ``method`` defaults to the one
		that every pattern is scored with."""
		return select_instances(
			self.data,
			pattern,
			instances,
			self.mode,
			self.graph_type,
			self.config,
			self.theoretical,
			check=False,
			method=method or self.method,
		)

	def has_disjoint(
		self,
		pattern: Graph,
		instances: InstanceList,
		minimum: int,
		limit: int = MINIMUM_LIMIT,
	) -> bool:
		"""Whether ``minimum`` of the instances share no vertices.

		The answer is exact for a minimum of 1 or 2. For more, it is ``True`` when the
		search takes more than ``limit`` steps without settling it.
		"""
		if len(instances) < minimum:
			return False
		if minimum == 1 or not pattern.edges:
			return True
		sets = list({frozenset(vertices) for vertices, _ in instances.rows()})
		if minimum == 2:
			return _two_disjoint(sets)
		used: set[int] = set()
		taken = 0
		for x in sets:
			if used.isdisjoint(x):
				used |= x
				taken += 1
				if taken == minimum:
					return True
		found = select_instances(
			self.data,
			pattern,
			instances,
			Mode.NON_COLLAPSING,  # the count does not depend on the mode
			self.graph_type,
			self.config,
			check=False,
			method=Method.AUTO,
			objective=Objective.SIZE,
			limit=limit,
		)
		return len(found.instances) >= minimum or not found.optimal


def _two_disjoint(sets: Sequence[frozenset[int]]) -> bool:
	"""Whether two of the sets are disjoint."""
	total = len(sets)
	at: dict[int, list[int]] = {}
	for i, x in enumerate(sets):
		for v in x:
			at.setdefault(v, []).append(i)
	if any(len(members) == total for members in at.values()):
		return False  # all of them share a vertex
	# The sets that meet x number at most the sum over its vertices, so usually
	# the first x tried has a partner. Bit sets settle the rest.
	order = sorted(range(total), key=lambda i: sum(len(at[v]) for v in sets[i]))
	if sum(len(at[v]) for v in sets[order[0]]) < total:
		return True
	masks = {}
	for v, members in at.items():
		bits = bytearray(total // 8 + 1)
		for i in members:
			bits[i >> 3] |= 1 << (i & 7)
		masks[v] = int.from_bytes(bits, "little")
	everything = (1 << total) - 1
	for i in order:
		met = 0
		for v in sets[i]:
			met |= masks[v]
		if met != everything:
			return True
	return False

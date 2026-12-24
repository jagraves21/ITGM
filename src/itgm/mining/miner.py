"""The search for the patterns that compress a graph best.

:class:`Miner` searches one pattern size at a time (breadth-first search):
:meth:`Miner.step` extends every pattern of the last size by one edge or label, in
every way that occurs in the data, and scores the new patterns. :func:`mine` runs it to
the end.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain

from itgm.codes.config import CodeConfig
from itgm.compression import Method, Mode, Selection
from itgm.errors import MiningError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.mining.duplicates import CHECKS
from itgm.mining.extend import Extender, Parent
from itgm.mining.places import (
	AUTOMORPHISMS,
	Permutation,
	canonical_generators,
	edge_generators,
)
from itgm.mining.result import MinedPattern, MiningResult
from itgm.mining.scoring import RESCORED, TWO_STAGE, Scorer
from itgm.mining.store import InstanceList, MemoryStore

MAX_INSTANCES = 1_000_000
"""How many instances one size may have, in memory, when :func:`mine` chooses the
largest size."""


@dataclass
class _Known:
	"""A pattern of the last size, to be extended."""

	number: int
	graph: Graph
	generators: list[Permutation] | None
	"""``None`` until they are needed, if they come from the canonical search."""


@dataclass
class _Scored:
	"""A pattern in the running for the top k."""

	number: int
	graph: Graph
	size: int
	mdl: int | float
	smallest: tuple[int, ...]
	num_instances: int
	selection: Selection

	@property
	def rank(self) -> tuple:
		"""Lower is better. Lengths are rounded so that theoretical ones can tie."""
		return (round(self.mdl, 6), self.size, self.smallest)


def _check_int(name: str, value: object, least: int) -> None:
	if isinstance(value, bool) or not isinstance(value, int) or value < least:
		raise MiningError(f"{name} must be an int >= {least}, got {value!r}")


def _check_name(name: str, value: object, names) -> None:
	if value not in tuple(names):
		raise MiningError(
			f"unknown {name} {value!r}; expected one of {', '.join(map(repr, names))}"
		)


class Miner:
	"""A breadth-first search, one pattern size at a time.

	The first :meth:`step` searches size 0, the single vertices, the next one size 1,
	the single edges and the vertices with two labels, and so on. The miner never
	decides how far to go: call :meth:`step` while :attr:`finished` is ``False``, and
	:meth:`result` at any time. The arguments are those of :func:`mine`.
	"""

	def __init__(
		self,
		data: Graph,
		top_k: int = 10,
		min_instances: int = 2,
		duplicates: str = "canonical",
		automorphisms: str = "canonical",
		selection: str = TWO_STAGE,
		mode: Mode | str = Mode.LOSSLESS,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
	) -> None:
		if not isinstance(data, Graph):
			raise MiningError(f"the data must be a Graph, got {data!r}")
		_check_int("top_k", top_k, 1)
		_check_int("min_instances", min_instances, 1)
		_check_name("duplicates", duplicates, CHECKS)
		_check_name("automorphisms", automorphisms, AUTOMORPHISMS)
		if graph_type is not None:
			data = data.as_type(graph_type)
		self.data = data
		self.top_k, self.min_instances = top_k, min_instances
		self._new_check = CHECKS[duplicates]
		self._lookup = automorphisms == "lookup"
		self._extender = Extender(data)
		self._scorer = Scorer(data, mode, graph_type, config, theoretical, selection)
		self._store = MemoryStore()
		self._level: list[_Known] = []
		self._best: list[_Scored] = []
		self._numbers = 0
		self.size = -1
		"""The last size searched, or -1 before the first step."""

	@property
	def finished(self) -> bool:
		"""Whether there is nothing left to extend."""
		return self.size >= 1 and not self._level

	def step(self) -> None:
		"""Search the next size."""
		if self.finished:
			raise MiningError("the search is finished")
		size = self.size + 1
		if size == 0:
			new = self._smallest(self._extender.single_vertices())
		elif size == 1:
			edges = self._smallest(self._extender.single_edges())
			new = chain(self._extended(), edges)
		else:
			new = self._extended()
		level, scored = [], []
		for graph, instances, generators in new:
			if not self._scorer.has_disjoint(graph, instances, self.min_instances):
				continue
			number, self._numbers = self._numbers, self._numbers + 1
			self._store.save(number, instances)
			level.append(_Known(number, graph, generators))
			scored.append(self._score(number, graph, size, instances))
		self._keep_best(scored)
		self._level, self.size = level, size

	def count_next(self) -> int:
		"""The most instances that the patterns of the next size can have together.

		It is the number of ways to add one edge or label to an instance of the last
		size, so it can count an instance once for each step back from it.
		"""
		if self.size < 0:
			return sum(map(len, self._extender.vertex_labels))
		first = self._extender.count_edges() if self.size == 0 else 0
		return first + sum(
			self._extender.count(known.graph, self._store.load(known.number))
			for known in self._level
		)

	def result(self, complete: bool | None = None) -> MiningResult:
		"""The best patterns so far. ``complete`` defaults to :attr:`finished`."""
		uncompressed = self._scorer.uncompressed
		return MiningResult(
			patterns=tuple(
				MinedPattern(
					graph=x.graph,
					size=x.size,
					mdl=x.mdl,
					bits_saved=uncompressed - x.mdl,
					num_instances=x.num_instances,
					instances=x.selection.instances,
					optimal=x.selection.optimal,
				)
				for x in self._best
			),
			uncompressed=uncompressed,
			largest_size=self.size,
			complete=self.finished if complete is None else complete,
		)

	# -- the search ---------------------------------------------------------------

	def _smallest(self, patterns) -> Iterator[tuple]:
		for graph, instances in patterns:
			yield graph, instances, edge_generators(graph)

	def _extended(self) -> Iterator[tuple]:
		"""Each new pattern of the next size, with its instances and generators."""
		check = self._new_check()
		for known in self._level:
			instances = self._store.load(known.number)
			if known.generators is None:
				known.generators = canonical_generators(known.graph)
			parent = Parent(self._extender, known.graph, instances, known.generators)
			check.start(parent)
			for extension in self._extender.extensions(parent):
				if check.is_known(extension):
					continue
				found = extension.collect()
				if check.add(extension, found):
					generators = (
						extension.lookup_generators(found) if self._lookup else None
					)
					yield extension.graph, found, generators
			self._store.drop(known.number)

	# -- scoring ------------------------------------------------------------------

	def _score(
		self,
		number: int,
		graph: Graph,
		size: int,
		instances: InstanceList,
		method: Method | None = None,
	) -> _Scored:
		selection = self._scorer.select(graph, instances, method)
		return _Scored(
			number=number,
			graph=graph,
			size=size,
			mdl=self._scorer.pattern_length(graph) + selection.length,
			smallest=self._extender.key(graph, *instances.row(0)),
			num_instances=len(instances),
			selection=selection,
		)

	def _keep_best(self, scored: list[_Scored]) -> None:
		"""Update the top k with the patterns of one size, whose instances are still
		in the store."""
		scored.sort(key=lambda x: x.rank)
		if self._scorer.two_stage:
			for i, x in enumerate(scored[: max(RESCORED, self.top_k)]):
				instances = self._store.load(x.number)
				scored[i] = self._score(
					x.number, x.graph, x.size, instances, Method.AUTO
				)
		saving = [x for x in scored if x.mdl < self._scorer.uncompressed]
		self._best = sorted([*self._best, *saving], key=lambda x: x.rank)[: self.top_k]


def mine(
	data: Graph,
	top_k: int = 10,
	max_size: int | None = None,
	min_instances: int = 2,
	duplicates: str = "canonical",
	automorphisms: str = "canonical",
	selection: str = TWO_STAGE,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
) -> MiningResult:
	"""The ``top_k`` patterns with the smallest :math:`L(H) + L(D \\mid H)`.

	Every connected pattern of size up to ``max_size`` with at least
	``min_instances`` disjoint instances is scored on its own. A pattern's size is its
	number of edges, plus the labels beyond the first of each vertex and edge. Without a
	``max_size``, the search goes on while the next size is sure to have at most
	:data:`MAX_INSTANCES` instances; the result says how far it got. Ties go to the
	smaller pattern, then to the one with the smallest instance.

	``duplicates`` is how a pattern reached before is recognized (see
	:mod:`~itgm.mining.duplicates`), and ``automorphisms`` where the symmetries of a
	pattern come from (see :mod:`~itgm.mining.places`). Neither changes the result.

	``selection`` is how the disjoint instances behind a score are chosen: a
	:class:`~itgm.compression.select.Method`, or ``"two-stage"``, which scores every
	pattern with ``greedy`` and the best 10 of each size (or ``top_k``, if larger)
	again with ``auto``. Only ``"exact"`` guarantees the true best patterns; it
	raises :class:`~itgm.errors.CompressionError` if a choice takes too many steps.
	Choosing instances takes most of the time; ``greedy`` is the fastest.
	``mode``, ``graph_type``, ``config`` and ``theoretical`` say how lengths are
	measured, as in :func:`~itgm.compression.length.mdl_score`.

	Raises :class:`~itgm.errors.MiningError` for bad arguments and if memory runs out.
	"""
	if max_size is not None:
		_check_int("max_size", max_size, 0)
	miner = Miner(
		data,
		top_k,
		min_instances,
		duplicates,
		automorphisms,
		selection,
		mode,
		graph_type,
		config,
		theoretical,
	)
	try:
		while not miner.finished and miner.size != max_size:
			if max_size is None and miner.count_next() > MAX_INSTANCES:
				return miner.result(complete=False)
			miner.step()
	except MemoryError:
		raise MiningError(
			f"out of memory while searching patterns of size {miner.size + 1}; "
			f"use a max_size of at most {max(miner.size, 0)}"
		) from None
	return miner.result(complete=True)

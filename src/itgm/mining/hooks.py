"""The user's own functions: ranking, filtering and watching a search.

``importance``
    is called with a :class:`Candidate` and returns a number. The patterns with the
    largest importance are the best ones, in place of those that save the most bits.
``filter``
    is called once with each new :class:`Candidate`, and returns a :class:`Verdict`.
``watch``
    is called with a :class:`Status` after each new pattern, after each pattern that was
    extended and after each size. It can stop the search.

A search always scores its patterns by :math:`L(H) + L(D \\mid H)` as well, so the
reported lengths mean the same with and without these functions.
"""

from __future__ import annotations

import enum
import math
import time
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from numbers import Real
from typing import TYPE_CHECKING

from itgm.compression import Instance, Selection
from itgm.errors import MiningError
from itgm.graphs import Dataset, Part
from itgm.graphs.graph import Graph

if TYPE_CHECKING:
	from itgm.mining.joined import Joined
	from itgm.mining.miner import Miner
	from itgm.mining.result import MinedPattern, MiningResult, SizeCount
	from itgm.mining.scoring import Scorer
	from itgm.mining.store import InstanceList


class Verdict(enum.Enum):
	"""What to do with a pattern. A filter can also return the value, such as
	``"hide"``, or ``True`` for ``KEEP`` and ``False`` for ``PRUNE``."""

	KEEP = "keep"
	"""Report it if it is among the best, and extend it."""
	HIDE = "hide"
	"""Never report it, but extend it."""
	PRUNE = "prune"
	"""Neither report nor extend it, as if it had too few instances. A larger pattern
	that contains it is still found if it can be built another way."""

	@classmethod
	def of(cls, answer: object) -> Verdict:
		"""The verdict that a filter's answer stands for."""
		if isinstance(answer, cls):
			return answer
		if isinstance(answer, str):
			if answer in [v.value for v in cls]:
				return cls(answer)
		elif isinstance(answer, bool) or type(answer).__name__ in ("bool_", "bool"):
			return cls.KEEP if answer else cls.PRUNE
		raise MiningError(
			"the filter must return True, False, 'keep', 'hide' or 'prune', "
			f"got {answer!r}"
		)


class Candidate:
	"""A new pattern, as ``importance`` and ``filter`` see it.

	Its score is worked out when it is first looked at. A filter that prunes by the
	graph alone therefore also saves the time to score what it prunes.
	"""

	def __init__(
		self,
		scorer: Scorer,
		data: Joined,
		graph: Graph,
		size: int,
		instances: InstanceList,
		selection: Selection | None = None,
	) -> None:
		self._scorer, self._joined = scorer, data
		self.data: Dataset = data.dataset
		"""The data graphs with their label names. A single graph is a dataset of
		one."""
		self.graph = graph
		self.size = size
		"""Its number of edges, plus the labels beyond the first of each vertex and
		edge."""
		self.all_instances: Sequence[Instance] = instances
		"""Every instance in the data, overlapping ones included. In a collection, the
		vertices of all graphs are numbered in one sequence, and so are the edges;
		:attr:`all_instances_by_graph` has the numbers of each graph."""
		if selection is not None:
			self._selection = selection

	def __repr__(self) -> str:
		return f"<Candidate of size {self.size}: {self.graph!r}>"

	@property
	def num_instances(self) -> int:
		"""How many instances it has, overlapping ones included."""
		return len(self.all_instances)

	@cached_property
	def num_graphs(self) -> int:
		"""How many graphs of a collection have an instance."""
		return self._joined.num_graphs(self.all_instances)

	@property
	def all_instances_by_graph(self) -> tuple[tuple[Instance, ...], ...]:
		"""Every instance in each graph, with that graph's own numbers."""
		return self._joined.split(self.all_instances)

	# -- label names --------------------------------------------------------------

	def _names(self, part: Part, labels: frozenset[int]) -> frozenset[Hashable]:
		names = self.data.label_maps.get(part)
		return labels if names is None else frozenset(map(names.name, labels))

	@cached_property
	def vertex_names(self) -> tuple[frozenset[Hashable], ...]:
		"""The names of each vertex's labels. Labels without names stay numbers."""
		return tuple(self._names(Part.VERTEX, x) for x in self.graph.vertex_labels)

	@cached_property
	def edge_names(self) -> tuple[frozenset[Hashable], ...]:
		"""The names of each edge's labels, in the order of ``graph.edges``."""
		return tuple(self._names(e.part, e.labels) for e in self.graph.edges)

	# -- the score ----------------------------------------------------------------

	@cached_property
	def _selection(self) -> Selection:
		return self._scorer.select(self.graph, self.all_instances)

	@property
	def instances(self) -> tuple[Instance, ...]:
		"""The disjoint instances that its score compresses the data by, numbered like
		:attr:`all_instances`."""
		return self._selection.instances

	@property
	def instances_by_graph(self) -> tuple[tuple[Instance, ...], ...]:
		"""Those in each graph, with that graph's own numbers. A graph that the score
		does not compress has none."""
		return self._joined.split(self.instances)

	@property
	def optimal(self) -> bool:
		"""Whether those are proven to be a best choice."""
		return self._selection.optimal

	@cached_property
	def pattern_length(self) -> int | float:
		""":math:`L(H)`, in bits."""
		return self._scorer.pattern_length(self.graph)

	@property
	def data_length(self) -> int | float:
		""":math:`L(D \\mid H)`, in bits."""
		return self._selection.length

	@property
	def uncompressed(self) -> int | float:
		""":math:`L(D)`, in bits."""
		return self._scorer.uncompressed

	@property
	def mdl(self) -> int | float:
		""":math:`L(H) + L(D \\mid H)`, in bits. Smaller is better."""
		return self.pattern_length + self.data_length

	@property
	def bits_saved(self) -> int | float:
		""":math:`L(D)` minus :attr:`mdl`. Larger is better, and it is negative for a
		pattern that does not compress the data."""
		return self.uncompressed - self.mdl


@dataclass(frozen=True)
class Status:
	"""How a search is going, as ``watch`` sees it."""

	event: str
	"""What just happened: ``"pattern"``, a new pattern was found; ``"extended"``, every
	extension of a pattern of the size before was tried; or ``"size"``, a size was
	finished. A search that extends one pattern at a time has no ``"size"``, because it
	finishes none before the end."""
	size: int
	"""The size being searched or, for ``"size"``, the one just finished."""
	pattern: MinedPattern | None
	"""The new pattern, for ``"pattern"``. With two-stage selection, its score can still
	improve when the size is finished."""
	found: int
	"""How many patterns of this size were found so far, without pruned ones."""
	extended: int
	"""How many patterns of the size before were extended so far. In a search
	that extends one pattern at a time, how many patterns of any size."""
	to_extend: int
	"""How many patterns the size before has. In a search that extends one
	pattern at a time, how many patterns were extended or are waiting for it."""
	seconds: float
	"""The time since the search was started, or resumed."""
	_miner: Miner = field(repr=False, compare=False)

	@property
	def best(self) -> tuple[MinedPattern, ...]:
		"""The best patterns of the sizes that are finished, best first. In a
		search that extends one pattern at a time, those found before the last step."""
		return self.result().patterns

	@property
	def sizes(self) -> tuple[SizeCount, ...]:
		"""How many patterns and instances the finished sizes have."""
		return self.result().sizes

	def result(self) -> MiningResult:
		"""The result of the sizes that are finished, which can be saved."""
		return self._miner.result(stopped="the search was still going on")

	def stop(self, reason: str = "the watch function stopped it") -> None:
		"""End the search once ``watch`` returns. What was found of an unfinished size
		is left out of the result; one that extends one pattern at a time keeps it. A
		search with an output folder can be resumed."""
		self._miner._stop(reason)


Importance = Callable[[Candidate], float]
Filter = Callable[[Candidate], "Verdict | str | bool"]
Watch = Callable[[Status], object]


class Hooks:
	"""The functions that a search was given."""

	def __init__(
		self,
		importance: Importance | None = None,
		filter: Filter | None = None,
		watch: Watch | None = None,
	) -> None:
		for name, function in (
			("importance", importance),
			("filter", filter),
			("watch", watch),
		):
			if function is not None and not callable(function):
				raise MiningError(f"{name} must be a function, got {function!r}")
		self._importance, self._filter, self.watch = importance, filter, watch
		self.started = time.monotonic()

	def importance(self, candidate: Candidate) -> float | None:
		"""A pattern's importance, or ``None`` without a function for it."""
		if self._importance is None:
			return None
		value = self._importance(candidate)
		if not isinstance(value, Real) or math.isnan(value):
			raise MiningError(
				f"the importance function must return a number, got {value!r}"
			)
		return float(value)

	def verdict(self, candidate: Candidate) -> Verdict:
		if self._filter is None:
			return Verdict.KEEP
		return Verdict.of(self._filter(candidate))

"""What a search returns."""

from __future__ import annotations

import os
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, NamedTuple

from itgm.compression import Instance
from itgm.errors import MiningError
from itgm.graphs.graph import Graph

if TYPE_CHECKING:
	from itgm.mining.joined import Joined
	from itgm.mining.settings import Settings


@dataclass(frozen=True)
class MinedPattern:
	"""A pattern and its score."""

	id: int
	"""Patterns are numbered ``0, 1, 2, ...`` in the order they are found."""
	graph: Graph
	size: int
	"""Its number of edges, plus the labels beyond the first of each vertex and
	edge."""
	pattern_length: int | float
	""":math:`L(H)`, in bits."""
	data_length: int | float
	""":math:`L(D \\mid H)`, in bits."""
	uncompressed: int | float
	""":math:`L(D)`, in bits."""
	num_instances: int
	"""How many instances it has in all the data, overlapping ones included. In
	multi-labeled data, two that use different labels of the same vertices and edges
	count as two."""
	optimal: bool
	"""Whether the disjoint instances behind the score are proven to be a best
	choice."""
	instances: tuple[Instance, ...] | None
	"""The disjoint instances that the score compresses the data by. ``None`` for a
	pattern read from a folder: see :meth:`~itgm.mining.saved.Run.chosen`. In a
	collection, the vertices of all graphs are numbered in one sequence, and so are the
	edges; :attr:`instances_by_graph` has the numbers of each graph."""
	importance: float | None = None
	"""What the search's ``importance`` function returned, if it had one."""
	hidden: bool = False
	"""Whether the search's ``filter`` hid the pattern from the best ones."""
	num_graphs: int = 1
	"""How many graphs of a collection have an instance: the pattern's graph
	support."""
	joined: Joined | None = field(default=None, repr=False, compare=False)
	"""The data, to number the instances by graph."""

	@property
	def instances_by_graph(self) -> tuple[tuple[Instance, ...], ...] | None:
		"""The :attr:`instances` in each graph, with that graph's own numbers. A graph
		that the score does not compress has none."""
		if self.instances is None:
			return None
		if self.joined is None:
			return (self.instances,)
		return self.joined.split(self.instances)

	@property
	def mdl(self) -> int | float:
		""":math:`L(H) + L(D \\mid H)`, in bits."""
		return self.pattern_length + self.data_length

	@property
	def bits_saved(self) -> int | float:
		""":math:`L(D)` minus :attr:`mdl`."""
		return self.uncompressed - self.mdl


class SizeCount(NamedTuple):
	"""How many patterns of one size were searched, and their instances."""

	patterns: int
	instances: int


@dataclass(frozen=True)
class Progress:
	"""How far a search has come."""

	uncompressed: int | float
	sizes: tuple[SizeCount, ...]
	"""The patterns of size ``0, 1, 2, ...``."""
	top: tuple[int, ...]
	"""The IDs of the best patterns, best first."""


class ExtensionGraph:
	"""Every pattern searched, and which ones grow into which.

	A child is a parent with one more edge or label. A single edge has no parent, unless
	the search started from a single vertex that it was given.
	"""

	def __init__(
		self, patterns: Sequence[MinedPattern], links: Sequence[tuple[int, int]]
	) -> None:
		self.patterns = tuple(patterns)
		"""The patterns, by ID."""
		self.links = tuple(links)
		"""``(parent, child)`` IDs, sorted."""

	def __eq__(self, other: object) -> bool:
		if not isinstance(other, ExtensionGraph):
			return NotImplemented
		return (self.patterns, self.links) == (other.patterns, other.links)

	__hash__ = None  # type: ignore[assignment]

	@cached_property
	def _by_child(self) -> list[tuple[int, int]]:
		return sorted((child, parent) for parent, child in self.links)

	def children(self, number: int) -> list[int]:
		"""The IDs of the patterns one step larger."""
		return _second(self.links, number)

	def parents(self, number: int) -> list[int]:
		"""The IDs of the patterns one step smaller."""
		return _second(self._by_child, number)


def _second(pairs: Sequence[tuple[int, int]], first: int) -> list[int]:
	start = bisect_left(pairs, (first,))
	stop = bisect_left(pairs, (first + 1,))
	return [y for _, y in pairs[start:stop]]


@dataclass(frozen=True)
class Origin:
	"""Where a result comes from, to save it or read more of it."""

	data: Joined
	settings: Settings
	progress: Progress
	folder: str | os.PathLike | None
	"""The results folder, or ``None`` if the search ran in memory."""
	load: Callable[[int], Sequence[Instance]]
	"""Every instance of a pattern."""
	initial: tuple[Graph, ...] = ()
	"""The patterns that the search started from, if it was given any."""


@dataclass(frozen=True)
class MiningResult:
	"""The result of :func:`~itgm.mining.miner.mine`."""

	patterns: tuple[MinedPattern, ...]
	"""The best patterns, best first. Only patterns that save bits are listed, unless
	the search had an ``importance`` function."""
	uncompressed: int | float
	""":math:`L(D)`, in bits."""
	largest_size: int
	"""The largest pattern size that was searched."""
	complete: bool
	"""Whether the search did all that it was asked for. ``False`` when it stopped
	because the next size could have had too many instances or did not fit on the disk,
	or at ``max_patterns``, or when a ``watch`` function stopped it. See also
	:attr:`exhaustive`."""
	stopped: str
	"""Why the search ended."""
	sizes: tuple[SizeCount, ...]
	"""How many patterns and instances of size ``0, 1, 2, ...`` were searched."""
	extension_graph: ExtensionGraph | None
	"""Every pattern searched and the steps between them, if asked for."""
	_origin: Origin = field(repr=False, compare=False)

	@property
	def exhaustive(self) -> bool:
		"""Whether every pattern that ``max_size``, ``min_instances``, ``min_graphs``,
		the ``filter`` and the ``initial_patterns`` allow was searched. A beam search is
		exhaustive only if it is :attr:`complete` and no size that it extended had more
		patterns than its ``beam_width``. A branch and bound search that is complete
		counts as exhaustive: what it left out cannot be among the best patterns."""
		width = self._origin.settings.beam_width
		return self.complete and (
			width is None or all(x.patterns <= width for x in self.sizes[:-1])
		)

	def instances(self, number: int) -> Sequence[Instance]:
		"""Every instance of the pattern with this ID, overlapping ones included. The
		search must have kept them, with ``save_instances="all"``. In a collection, they
		are numbered like :attr:`MinedPattern.instances`."""
		if self._origin.settings.save_instances != "all":
			raise MiningError(
				'the search did not keep every instance; use save_instances="all"'
			)
		graph = self.extension_graph
		saved = self.patterns if graph is None else graph.patterns
		if not any(p.id == number for p in saved):
			raise MiningError(f"no pattern {number} was saved")
		return self._origin.load(number)

	def instances_by_graph(self, number: int) -> tuple[tuple[Instance, ...], ...]:
		"""The same for each graph of a collection, with that graph's own numbers."""
		return self._origin.data.split(self.instances(number))

	def save(self, folder: str | os.PathLike) -> None:
		"""Save the result of a search in memory to a new folder, as if the search had
		run there. See :func:`~itgm.mining.saved.open_run`."""
		from itgm.mining.saved import save_result

		if self._origin.folder is not None:
			raise MiningError(f"the result is already saved in {self._origin.folder}")
		save_result(self, folder)

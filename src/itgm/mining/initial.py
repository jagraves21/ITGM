"""The patterns that a search starts from, if the user gives it any.

A search usually starts from every single vertex and edge. With initial patterns, it
starts from those instead and finds only patterns that contain one of them. Every
instance of an initial pattern is found first, because :mod:`~itgm.mining.extend` needs
complete instance lists.

An initial pattern can be of any size. A search of one size after another adds it when
it comes to that size, before it extends the patterns that are one smaller.
"""

from __future__ import annotations

from collections.abc import Iterable

from itgm import _backend
from itgm.compression.instances import check_pattern
from itgm.errors import CompressionError, GraphError, MiningError
from itgm.graphs import Dataset, Graph, GraphType, match_labels
from itgm.mining.extend import Extender, KeyMaker
from itgm.mining.joined import Joined
from itgm.mining.store import InstanceList


def pattern_size(pattern: Graph) -> int:
	"""The number of edges, plus the labels beyond the first of each vertex and edge."""
	labels = (*pattern.vertex_labels, *(e.labels for e in pattern.edges))
	return len(pattern.edges) + sum(max(len(x) - 1, 0) for x in labels)


def is_connected(graph: Graph) -> bool:
	"""Whether the edges of a graph join all its vertices."""
	left, reached, found = [0], {0}, set()
	while left:
		for e in graph.incident_edges(left.pop()):
			if e not in found:
				found.add(e)
				new = graph.edges[e].all_vertices() - reached
				reached |= new
				left += new
	return len(reached) == graph.num_vertices


def fit_initial(
	given: Graph | Dataset | Iterable[Graph], data: Joined | Dataset, t: GraphType
) -> tuple[Graph, ...]:
	"""The initial patterns that the user gave, viewed as graphs of type ``t`` like the
	data. Those of a dataset get the data's label numbers, by name where both have
	names. Raises :class:`~itgm.errors.MiningError` if one does not fit."""
	if isinstance(given, Graph):
		given = Dataset(given)
	if isinstance(given, Dataset):
		graphs, maps = list(given), given.label_maps
	else:
		try:
			graphs, maps = list(given), None
		except TypeError:
			graphs = [given]
	if not graphs:
		raise MiningError("initial_patterns has no pattern")
	data = Joined.of(data)
	graph, out = data.graph, []
	alphabets = graph.as_type(t).alphabets
	for i, pattern in enumerate(graphs):
		which = f"initial pattern {i}" if len(graphs) > 1 else "the initial pattern"
		if not isinstance(pattern, Graph):
			raise MiningError(f"{which} must be a Graph, got {pattern!r}")
		if not is_connected(pattern):
			raise MiningError(f"{which} must be connected")
		try:
			single = Dataset(pattern, maps)
			(pattern,) = match_labels(single, graph.alphabets, data.dataset.label_maps)
			check_pattern(pattern, graph, graph.minimal_type())
		except (CompressionError, GraphError) as exc:
			raise MiningError(f"{which} does not fit the data: {exc}") from None
		pattern = pattern.as_type(t)
		out.append(
			Graph(pattern.num_vertices, pattern.edges, pattern.vertex_labels, alphabets)
		)
	return tuple(out)


def check_sizes(patterns: Iterable[Graph], max_size: int | None) -> None:
	"""Refuse initial patterns that are larger than the search may go."""
	largest = max(map(pattern_size, patterns), default=0)
	if max_size is not None and largest > max_size:
		raise MiningError(
			f"an initial pattern has size {largest}, so max_size must be at least "
			f"that, got {max_size}"
		)


class InitialPatterns:
	"""The initial patterns of a search, with their instances."""

	def __init__(self, extender: Extender, patterns: Iterable[Graph]) -> None:
		self._extender = extender
		self._by_size: dict[int, list[Graph]] = {}
		for pattern in patterns:
			self._by_size.setdefault(pattern_size(pattern), []).append(pattern)
		self._found: dict[int, list[tuple[Graph, InstanceList]]] = {}
		self.largest = max(self._by_size, default=-1)
		"""The largest size, or -1 if there are no initial patterns."""

	def __bool__(self) -> bool:
		return bool(self._by_size)

	def of_size(self, size: int) -> list[tuple[Graph, InstanceList]]:
		"""The initial patterns of one size with all their instances, in the order they
		were given. Those that occur nowhere or came before are left out. They are kept
		until :meth:`forget`."""
		if size not in self._found:
			found: dict[tuple[int, ...], tuple[Graph, InstanceList]] = {}
			for pattern in self._by_size.get(size, ()):
				instances = self._instances(pattern)
				if len(instances):
					key = self._extender.key(pattern, *instances.row(0))
					found.setdefault(key, (pattern, instances))
			self._found[size] = list(found.values())
		return self._found[size]

	def forget(self, size: int) -> None:
		"""Let go of the instances of a size."""
		self._found.pop(size, None)

	def _instances(self, pattern: Graph) -> InstanceList:
		"""Every instance of a pattern, as :meth:`Extension.collect
		<itgm.mining.extend.Extension.collect>` lists them."""
		key = KeyMaker(self._extender, pattern)
		rows: dict[tuple[int, ...], tuple[int, ...]] = {}
		data = self._extender.data
		# In multi-labeled data, an instance can come in several ways.
		for x in _backend.active().find_instances(data, pattern, None):
			rows.setdefault(key(x.vertices, x.edges), (*x.vertices, *x.edges))
		return InstanceList(
			pattern.num_vertices, pattern.num_edges(), (rows[k] for k in sorted(rows))
		)

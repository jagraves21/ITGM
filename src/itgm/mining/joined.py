"""A collection of graphs as one graph.

A search grows its patterns in one graph. For a collection, that is the *joined graph*:
all graphs side by side, their vertices numbered in one sequence, and their edges too.
Patterns are connected, so every instance lies inside one of the graphs, and the
instances of the joined graph are those of all the graphs. Only the scores need to know
which graph is which (see :mod:`~itgm.mining.scoring`).
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from itertools import accumulate

from itgm.compression import Instance
from itgm.graphs import Dataset, DirectedEdge, Graph, UndirectedEdge
from itgm.graphs.edges import Edge
from itgm.mining.store import InstanceList


class Joined:
	"""The graphs of a dataset, side by side as one. A single graph is that graph."""

	def __init__(self, data: Dataset) -> None:
		self.dataset = data
		self.vertex_starts = [0, *accumulate(g.num_vertices for g in data)]
		"""The number of the first vertex of each graph, and after them, the number of
		vertices of all graphs."""
		self.edge_starts = [0, *accumulate(g.num_edges() for g in data)]
		"""The same for the edges."""
		self.graph = data[0] if len(data) == 1 else self._join()

	@classmethod
	def of(cls, data: Dataset | Joined) -> Joined:
		return data if isinstance(data, cls) else cls(data)

	def _join(self) -> Graph:
		edges: list[Edge] = []
		for start, g in zip(self.vertex_starts, self.dataset, strict=False):
			for e in g.edges:
				if isinstance(e, UndirectedEdge):
					edges.append(
						UndirectedEdge({start + v for v in e.vertices}, e.labels)
					)
				else:
					tail = {start + v for v in e.tail}
					head = {start + v for v in e.head}
					edges.append(DirectedEdge(tail, head, e.labels))
		labels = [x for g in self.dataset for x in g.vertex_labels]
		return Graph(len(labels), edges, labels, self.dataset.alphabets)

	def __len__(self) -> int:
		"""How many graphs there are."""
		return len(self.dataset)

	def _runs(self, instances: InstanceList) -> Iterable[tuple[int, int, int]]:
		"""``(graph, start, stop)`` for each graph with instances: which part of a list
		they are. The instances are sorted by their keys, so those of a graph are next
		to each other, and the graphs in order."""
		first = instances.numbers[:: instances.width]
		start = 0
		while start < len(first):
			i = bisect_right(self.vertex_starts, first[start]) - 1
			end = self.vertex_starts[i + 1]
			stop = bisect_left(first, True, start, key=lambda v, end=end: v >= end)
			yield i, start, stop
			start = stop

	def num_graphs(self, instances: InstanceList) -> int:
		"""How many graphs have one of the instances of a pattern."""
		if len(self) == 1:
			return int(len(instances) > 0)
		return sum(1 for _ in self._runs(instances))

	def lists(self, instances: InstanceList) -> dict[int, list[Instance]]:
		"""The instances in each graph that has any, with that graph's own numbers."""
		out = {}
		for i, start, stop in self._runs(instances):
			v, e = self.vertex_starts[i], self.edge_starts[i]
			rows = map(instances.row, range(start, stop))
			out[i] = [_shifted(vertices, edges, -v, -e) for vertices, edges in rows]
		return out

	def split(self, instances: Iterable[Instance]) -> tuple[tuple[Instance, ...], ...]:
		"""The instances in each graph, with that graph's own numbers."""
		if len(self) == 1:
			return (tuple(instances),)
		out: list[list[Instance]] = [[] for _ in range(len(self))]
		for x in instances:
			i = bisect_right(self.vertex_starts, x.vertices[0]) - 1
			v, e = self.vertex_starts[i], self.edge_starts[i]
			out[i].append(_shifted(x.vertices, x.edges, -v, -e))
		return tuple(map(tuple, out))

	def join(self, i: int, instances: Iterable[Instance]) -> list[Instance]:
		"""Instances in graph ``i``, with the numbers of the joined graph."""
		v, e = self.vertex_starts[i], self.edge_starts[i]
		return [_shifted(x.vertices, x.edges, v, e) for x in instances]


def _shifted(vertices: Sequence[int], edges: Sequence[int], v: int, e: int) -> Instance:
	return Instance._of(tuple([x + v for x in vertices]), tuple([x + e for x in edges]))

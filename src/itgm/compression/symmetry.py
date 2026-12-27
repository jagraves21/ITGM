"""Choosing one of the equivalent ways to lay a symmetric pattern over an instance.

A pattern can be laid over the same data vertices and edges in as many ways as it has
automorphisms, which can be a factorial number: a star with 6 equal leaves fits each of
its instances in 720 ways. :func:`first_way` gives conditions that exactly one of them
meets, the one whose data vertices come first when they are listed by pattern vertex,
so a search can leave the others early.

``docs/theory/compression.md`` proves that the conditions do this.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise

from itgm.codes.canonical import automorphism_generators
from itgm.codes.permutations import Permutation, compose, inverse, reduced
from itgm.graphs.edges import Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.labels import Alphabets


def _moved(edge: Edge, to: Mapping[int, int]) -> tuple:
	"""The ends and labels of ``edge`` once each vertex ``x`` in ``to`` is ``to[x]``."""
	if isinstance(edge, UndirectedEdge):
		return (frozenset([to.get(x, x) for x in edge.vertices]), edge.labels)
	return (
		frozenset([to.get(x, x) for x in edge.tail]),
		frozenset([to.get(x, x) for x in edge.head]),
		edge.labels,
	)


def _can_swap(pattern: Graph, x: int, y: int) -> bool:
	"""Whether swapping two vertices is an automorphism."""
	at_x, at_y = pattern.incident_edges(x), pattern.incident_edges(y)
	if pattern.vertex_labels[x] != pattern.vertex_labels[y] or len(at_x) != len(at_y):
		return False
	edges = [pattern.edges[k] for k in {*at_x, *at_y}]
	swap = {x: y, y: x}
	return Counter(_moved(e, {}) for e in edges) == Counter(
		_moved(e, swap) for e in edges
	)


def twins(pattern: Graph) -> list[list[int]]:
	"""The classes of vertices of which any two can be swapped: swapping them, and
	nothing else, is an automorphism. Each is sorted, and those of one are left out."""
	root = list(range(pattern.num_vertices))

	def find(x: int) -> int:
		while root[x] != x:
			root[x] = root[root[x]]
			x = root[x]
		return x

	# Two vertices without a common edge can be swapped if their edges look the same
	# with the vertex itself left open.
	alike: dict[tuple, int] = {}
	for x, labels in enumerate(pattern.vertex_labels):
		around = Counter(
			_moved(pattern.edges[k], {x: -1}) for k in pattern.incident_edges(x)
		)
		root[x] = alike.setdefault((labels, frozenset(around.items())), x)
	for edge in pattern.edges:
		tried: list[int] = []
		for x in sorted(edge.all_vertices()):
			for y in tried:
				if find(x) == find(y):
					break
				if _can_swap(pattern, x, y):
					root[find(x)] = find(y)
					break
			else:
				tried.append(x)
	classes: dict[int, list[int]] = {}
	for x in range(pattern.num_vertices):
		classes.setdefault(find(x), []).append(x)
	return [xs for xs in classes.values() if len(xs) > 1]


def _with_order(pattern: Graph, classes: Iterable[Sequence[int]]) -> Graph:
	"""``pattern`` with vertex labels that also tell the members of a class apart by
	their order, so that its automorphisms are those that keep the order."""
	rank = [0] * pattern.num_vertices
	for xs in classes:
		for i, x in enumerate(xs):
			rank[x] = i
	number: dict[tuple, int] = {}
	labels = [
		number.setdefault(key, len(number))
		for key in zip(pattern.vertex_labels, rank, strict=True)
	]
	sizes = pattern.alphabets
	alphabets = Alphabets(len(number), sizes.undirected, sizes.directed)
	return Graph(pattern.num_vertices, pattern.edges, labels, alphabets)


def _orbit(x: int, generators: Sequence[Permutation], n: int) -> dict[int, Permutation]:
	"""Every point that the group turns ``x`` into, with a member that does it."""
	found = {x: tuple(range(n))}
	queue = [x]
	for y in queue:
		for a in generators:
			if a[y] not in found:
				found[a[y]] = compose(a, found[y])
				queue.append(a[y])
	return found


def first_way(pattern: Graph) -> list[tuple[int, int]]:
	"""Pairs ``(x, y)`` of pattern vertices such that, of all the ways ``f`` to lay the
	pattern over the same data vertices and edges, only the first one has
	``f[x] < f[y]`` for every pair. The data must not be multi-labeled."""
	n = pattern.num_vertices
	classes = twins(pattern)
	pairs = [pair for xs in classes for pair in pairwise(xs)]
	# What is left of the group once the order of twins is fixed.
	generators = reduced(automorphism_generators(_with_order(pattern, classes)), n)
	for x in range(n):
		if not generators:
			break
		reached = _orbit(x, generators, n)
		if len(reached) == 1:
			continue
		pairs += [(x, y) for y in sorted(reached) if y != x]
		# Those that fix x, by Schreier's lemma.
		back = {y: inverse(b) for y, b in reached.items()}
		generators = reduced(
			(
				compose(back[a[y]], compose(a, b))
				for y, b in reached.items()
				for a in generators
			),
			n,
		)
	return pairs

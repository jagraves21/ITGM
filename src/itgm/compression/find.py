"""Finding the instances of a pattern in a graph.

:func:`find_instances` lays the pattern's vertices over data vertices one at a
time, each next to those already laid where the pattern allows, and backs up when
none is left to try. It tries only the neighbors that the right kinds of edges lead to
and that have enough such neighbors themselves, and leaves out the ways that differ
from another only by a symmetry of the pattern (see
:mod:`~itgm.compression.symmetry`). It finds every instance, of any graph type. There
can be very many, so it stops at a limit.

:func:`complete_instance` finds the edges of one instance from its vertices.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from functools import cached_property
from heapq import heapify, heappop, heappush
from itertools import islice
from typing import NamedTuple

from itgm import _backend
from itgm.compression.instances import Instance, _labels_fit, check_pattern
from itgm.compression.symmetry import first_way
from itgm.errors import CompressionError
from itgm.graphs.edges import Edge, Ends, UndirectedEdge, edge_ends
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType, Labeling
from itgm.graphs.labels import Part

FIND_LIMIT = 1_000_000
"""The default ``limit`` of :func:`find_instances`, in instances."""


def _image(edge: Edge, f: Sequence[int]) -> tuple:
	"""The ends of ``edge`` once each vertex ``x`` is replaced by ``f[x]``."""
	if isinstance(edge, UndirectedEdge):
		return (frozenset([f[x] for x in edge.vertices]),)
	return (frozenset([f[x] for x in edge.tail]), frozenset([f[x] for x in edge.head]))


class _Matcher:
	"""The data's edges by their ends, to match pattern edges against."""

	def __init__(self, data: Graph, pattern: Graph) -> None:
		self.data, self.pattern = data, pattern
		self.type: GraphType = data.minimal_type()
		self.every_way = any(self.type.labeling(p) is Labeling.MULTI for p in Part)
		"""Whether two ways to lay the pattern over the same vertices and edges can
		differ: only by which extra labels they leave."""
		self.twin: list[int | None] = []
		"""For each pattern edge, the last one before it with the same ends and
		labels."""
		last: dict[tuple, int] = {}
		for k, h in enumerate(pattern.edges):
			key = (*h.endpoint_key(), h.labels)
			self.twin.append(last.get(key))
			last[key] = k

	@cached_property
	def at(self) -> dict[tuple, list[int]]:
		"""The data edges by their ends."""
		at: dict[tuple, list[int]] = defaultdict(list)
		identity = range(self.data.num_vertices)
		for i, edge in enumerate(self.data.edges):
			at[_image(edge, identity)].append(i)
		return at

	def edges(self, k: int, f: Sequence[int]) -> list[int]:
		"""The data edges that can play pattern edge ``k`` under ``f``."""
		h = self.pattern.edges[k]
		labeling = self.type.labeling(h.part)
		return [
			i
			for i in self.at.get(_image(h, f), ())
			if _labels_fit(self.data.edges[i].labels, h.labels, labeling)
		]

	def assignments(self, f: Sequence[int]) -> Iterator[tuple[int, ...]]:
		"""Every way to choose distinct data edges for all the pattern's edges.

		Unless ``every_way``, each set of data edges comes once: pattern edges with
		the same ends and labels then take data edges in increasing order.
		"""
		options = [self.edges(k, f) for k in range(self.pattern.num_edges())]
		if not options:
			yield ()
			return
		chosen: list[int] = []
		stack = [iter(options[0])]
		while stack:
			i = next(stack[-1], None)
			if i is None:
				stack.pop()
				if chosen:
					chosen.pop()
				continue
			if i in chosen:
				continue
			twin = None if self.every_way else self.twin[len(chosen)]
			if twin is None or i > chosen[twin]:
				chosen.append(i)
				if len(chosen) == len(options):
					yield tuple(chosen)
					chosen.pop()
				else:
					stack.append(iter(options[len(chosen)]))


def _shape(ends: Sequence[tuple[int, int]]) -> tuple[int, ...]:
	"""The sorted roles of an edge's vertices, which tell how many ends of each kind it
	has."""
	return tuple(sorted([role for _, role in ends]))


class _Link(NamedTuple):
	"""What a data edge and its vertex ``v`` must be like to play a pattern edge and its
	vertex ``x``, seen from another vertex of that edge. Links that are equal are
	numbered once."""

	shape: tuple[int, ...]
	labels: frozenset[int]
	"""The pattern edge's labels."""
	here: int
	"""The role of the vertex it is seen from."""
	there: int
	"""The role of ``x``."""
	vertex: frozenset[int]
	"""The labels of ``x``."""


class _Place(NamedTuple):
	"""A pattern vertex in the order they are laid."""

	vertex: int
	links: list[tuple[int, int, int]]
	"""``(y, link, k)``: pattern edge ``k`` joins the vertex to ``y``, which is laid
	before it."""
	settled: list[int]
	"""The pattern edges with two vertices among ``links``, by place in that list: a
	neighbor over such a link is all they need."""
	ready: list[int]
	"""The other pattern edges whose last vertex this is."""
	above: list[int]
	"""The vertices laid before it that must have a smaller data vertex."""
	below: list[int]
	"""Those that must have a larger one."""


class _Finder:
	"""Lays the pattern over the data in every way, or with ``first_only`` in the first
	of the ways that use the same vertices and edges."""

	def __init__(self, m: _Matcher, first_only: bool) -> None:
		self.m = m
		data, pattern = m.data, m.pattern
		p = pattern.num_vertices
		self.seen: dict[int, tuple[Ends, tuple[int, ...]]] = {}
		"""The ends and the shape of the data edges that were looked at."""
		ends = self.ends = [edge_ends(e) for e in pattern.edges]

		numbers: dict[_Link, int] = {}
		# For each pattern vertex, the edges to other vertices as (y, link from y, k).
		around: list[list[tuple[int, int, int]]] = [[] for _ in range(p)]
		self.loops: list[list[int]] = [[] for _ in range(p)]
		"""For each pattern vertex, the pattern edges that touch only it."""
		needs: list[dict[int, set[int]]] = [defaultdict(set) for _ in range(p)]
		for k, h in enumerate(pattern.edges):
			if len(ends[k]) == 1:
				self.loops[ends[k][0][0]].append(k)
			shape = _shape(ends[k])
			for y, here in ends[k]:
				for x, there in ends[k]:
					if x != y:
						link = _Link(
							shape, h.labels, here, there, pattern.vertex_labels[x]
						)
						i = numbers.setdefault(link, len(numbers))
						around[x].append((y, i, k))
						needs[y][i].add(x)
		self.links = list(numbers)
		self.needs = [[(i, len(xs)) for i, xs in need.items()] for need in needs]
		"""For each pattern vertex, how many different neighbors it has over each
		link."""
		self.near: list[dict[int, dict[int, int]]] = [{} for _ in self.links]
		"""For each link, the data vertices it leads to from a data vertex, in order,
		each with one edge that does."""
		self.fitting: list[dict[int, bool]] = [{} for _ in range(p)]
		"""For each pattern vertex, whether a data vertex has what it needs."""

		by_labels: dict[frozenset[int], list[int]] = {}
		self.alike: list[list[int]] = []
		"""For each pattern vertex, the data vertices with fitting labels, in order."""
		for labels in pattern.vertex_labels:
			if labels not in by_labels:
				by_labels[labels] = [
					v
					for v, have in enumerate(data.vertex_labels)
					if _labels_fit(have, labels, m.type.vertex_labeling)
				]
			self.alike.append(by_labels[labels])
		self.places = self._plan(ends, around, first_way(pattern) if first_only else [])

	def _plan(self, ends, around, pairs: list[tuple[int, int]]) -> list[_Place]:
		"""The order: always a vertex with the most neighbors laid before it, and of
		those one with the fewest data vertices to try."""
		pattern = self.m.pattern
		p = pattern.num_vertices
		near = [{y for y, _, _ in around[x]} for x in range(p)]
		above, below = defaultdict(list), defaultdict(list)
		for x, y in pairs:
			above[y].append(x)
			below[x].append(y)
		linked = [0] * p

		def key(x: int) -> tuple[int, int, int, int]:
			degree = len(pattern.incident_edges(x))
			return (-linked[x], len(self.alike[x]), -degree, x)

		waiting = [key(x) for x in range(p)]
		heapify(waiting)
		done: set[int] = set()
		places = []
		while waiting:
			now = heappop(waiting)
			x = now[-1]
			if x in done or now[0] != -linked[x]:
				continue  # there is a newer entry
			links = [link for link in around[x] if link[0] in done]
			done.add(x)
			places.append(
				_Place(
					x,
					links,
					[i for i, (_, _, k) in enumerate(links) if len(ends[k]) == 2],
					[
						k
						for k in sorted({k for _, _, k in links})
						if len(ends[k]) > 2 and all(y in done for y, _ in ends[k])
					],
					[y for y in above[x] if y in done],
					[y for y in below[x] if y in done],
				)
			)
			for y in near[x] - done:
				linked[y] += 1
				heappush(waiting, key(y))
		return places

	def _look(self, e: int) -> tuple[Ends, tuple[int, ...]]:
		"""The ends and the shape of a data edge."""
		seen = self.seen.get(e)
		if seen is None:
			ends = edge_ends(self.m.data.edges[e])
			seen = self.seen[e] = (ends, _shape(ends))
		return seen

	def _edge(self, k: int, f: Sequence[int] | Mapping[int, int]) -> int | None:
		"""A data edge that can play pattern edge ``k`` under ``f``, found among those
		at the vertex that has the fewest."""
		data = self.m.data
		want = tuple(sorted([(f[x], role) for x, role in self.ends[k]]))
		labels = self.m.pattern.edges[k].labels
		for e in min((data.incident_edges(v) for v, _ in want), key=len):
			if self._look(e)[0] == want:
				edge = data.edges[e]
				if _labels_fit(edge.labels, labels, self.m.type.labeling(edge.part)):
					return e
		return None

	def _near(self, i: int, w: int) -> dict[int, int]:
		"""The data vertices that link ``i`` leads to from ``w``, in order."""
		found = self.near[i].get(w)
		if found is None:
			data, t = self.m.data, self.m.type
			shape, labels, here, there, vertex = self.links[i]
			found = {}
			for e in data.incident_edges(w):
				ends, its_shape = self._look(e)
				if its_shape != shape:
					continue
				edge = data.edges[e]
				if not _labels_fit(edge.labels, labels, t.labeling(edge.part)):
					continue
				if (w, here) in ends:
					for v, role in ends:
						if role == there and v != w and v not in found:
							found[v] = e
			allowed = data.vertex_labels
			found = {
				v: found[v]
				for v in sorted(found)
				if _labels_fit(allowed[v], vertex, t.vertex_labeling)
			}
			self.near[i][w] = found
		return found

	def _fits(self, x: int, v: int) -> bool:
		"""Whether data vertex ``v`` has enough edges and neighbors for ``x``."""
		fits = self.fitting[x].get(v)
		if fits is None:
			m = self.m
			at = {x: v}
			fits = (
				len(m.data.incident_edges(v)) >= len(m.pattern.incident_edges(x))
				and all(self._edge(k, at) is not None for k in self.loops[x])
				and all(len(self._near(i, v)) >= n for i, n in self.needs[x])
			)
			self.fitting[x][v] = fits
		return fits

	def _pool(self, place: _Place, f: list[int], used: set[int]) -> list[int]:
		"""The data vertices to try at a place, in order."""
		x = place.vertex
		low = max([f[y] for y in place.above], default=-1)
		high = min([f[y] for y in place.below], default=self.m.data.num_vertices)
		if not place.links:
			return [
				v
				for v in self.alike[x]
				if low < v < high and v not in used and self._fits(x, v)
			]
		near = [self._near(i, f[y]) for y, i, _ in place.links]
		if len(near) == 1:
			shared = near[0]
		else:
			near.sort(key=len)
			first, *rest = near
			shared = [v for v in first if all([v in others for others in rest])]
		fitting = self.fitting[x]
		return [
			v
			for v in shared
			if low < v < high
			and v not in used
			and (fitting[v] if v in fitting else self._fits(x, v))
		]

	def ways(self) -> Iterator[tuple[tuple[int, ...], tuple[int, ...]]]:
		"""The vertices and edges of every way."""
		m, places = self.m, self.places
		parallel = m.type.multi
		p = len(places)
		f, g = [-1] * p, [-1] * m.pattern.num_edges()
		used: set[int] = set()

		def lay(place: _Place, v: int) -> bool:
			"""Lay a vertex, and an edge for each pattern edge that it completes. With
			parallel edges, there can be other choices."""
			f[place.vertex] = v
			for k in place.ready:
				g[k] = self._edge(k, f)
				if g[k] is None:
					return False
			for k in self.loops[place.vertex]:
				g[k] = self._edge(k, f)
			for j in place.settled:
				y, i, k = place.links[j]
				g[k] = self.near[i][f[y]][v]
			return True

		stack = [iter(self._pool(places[0], f, used))]
		while stack:
			place = places[len(stack) - 1]
			used.discard(f[place.vertex])
			last = len(stack) == p
			for v in stack[-1]:
				if not lay(place, v):
					continue
				if not last:
					used.add(v)
					stack.append(iter(self._pool(places[len(stack)], f, used)))
					break
				if parallel:
					on = tuple(f)
					for edges in m.assignments(f):
						yield on, edges
				else:
					yield tuple(f), tuple(g)
			else:
				f[place.vertex] = -1
				stack.pop()


def find_instances(
	data: Graph, pattern: Graph, *, limit: int | None = FIND_LIMIT
) -> list[Instance]:
	"""Every instance of ``pattern`` in ``data``, sorted by vertices and edges.

	Instances may overlap; :func:`~itgm.compression.select.select_instances`
	chooses which to compress by. Laying the pattern over the same vertices and
	edges in another way gives the same instance, and the first way (by vertex and
	edge numbers) is returned. The exception is multi-labeled data, where the ways
	can leave different extra labels and so differ in length: there every way is
	returned.

	Raises :class:`~itgm.errors.CompressionError` if the pattern does not fit the
	data's type and alphabets, or if there are more than ``limit`` instances
	(``None`` for no limit).
	"""
	if not isinstance(data, Graph):
		raise CompressionError(f"the data must be a Graph, got {data!r}")
	bad = isinstance(limit, bool) or not isinstance(limit, int) or limit < 0
	if limit is not None and bad:
		raise CompressionError(f"limit must be an int >= 0 or None, got {limit!r}")
	check_pattern(pattern, data, data.minimal_type())
	return _backend.active().find_instances(data, pattern, limit)


def _find_instances(data: Graph, pattern: Graph, limit: int | None) -> list[Instance]:
	"""The pure-Python :func:`find_instances`, after its checks."""
	m = _Matcher(data, pattern)
	# Without room for an instance, the first way ends the search.
	first_only = not m.every_way and limit != 0
	found = []
	for way in _Finder(m, first_only).ways():
		if len(found) == limit:
			raise CompressionError(f"the pattern has more than {limit} instances")
		found.append(way)
	found.sort()
	return [Instance._of(*way) for way in found]


def count_distinct(instances: Sequence[Instance]) -> int:
	"""How many instances there are, counting those on the same vertices and edges
	once."""
	return len({(frozenset(x.vertices), frozenset(x.edges)) for x in instances})


def complete_instance(data: Graph, pattern: Graph, vertices: Sequence[int]) -> Instance:
	"""The instance of ``pattern`` on data ``vertices`` (one per pattern vertex, in
	order), with its edges filled in.

	Raises :class:`~itgm.errors.CompressionError` if there is none, or if parallel
	edges leave more than one choice.
	"""
	return _complete(_Matcher(data, pattern), vertices)


def _complete(m: _Matcher, vertices: Sequence[int]) -> Instance:
	pattern = m.pattern
	if len(vertices) != pattern.num_vertices:
		raise CompressionError(
			f"{len(vertices)} vertices are given, but the pattern has "
			f"{pattern.num_vertices}"
		)
	for k in range(pattern.num_edges()):
		if not m.edges(k, vertices):
			raise CompressionError(f"no edge of the data matches pattern edge {k}")
	choices = list(islice(m.assignments(vertices), 2))
	if not choices:
		raise CompressionError("the data has too few parallel edges for the pattern")
	if len(choices) > 1:
		raise CompressionError("more than one choice of edges fits; list the edges")
	return Instance(vertices, choices[0])

"""Finding the near matches of a pattern.

A **near match** lays a connected part of the norm over the data: some edges of the norm
may be missing, with the vertices that lose their last edge, and labels may differ.
Every edge that is left lies on a data edge of the same kind with exactly the images of
its vertices.

The search first takes away every set of at most ``max_changes`` edges that leaves the
norm in one piece. It then lays what is left over the data one vertex at a time, next to
those already laid, and gives up once more labels differ than are allowed. Two sets of
edges that leave isomorphic graphs behind give the same near matches, so it follows only
the first. It also leaves out the ways that differ only by a symmetry of what is left.

One place in the data can be explained in several ways. :func:`choose` keeps the one
with the fewest changes, and of those one with the fewest missing edges.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from itertools import combinations
from typing import NamedTuple

from itgad.changes import changes_of
from itgad.errors import AnomalyError
from itgm.codes.canonical import canonical_graph
from itgm.compression.find import _find_instances, _shape
from itgm.compression.symmetry import first_way
from itgm.graphs.edges import DirectedEdge, UndirectedEdge, edge_ends
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Labeling
from itgm.graphs.labels import Alphabets, Part


class NearMatch(NamedTuple):
	"""The data vertex and edge for each of the norm's, -1 for a missing one."""

	vertices: tuple[int, ...]
	edges: tuple[int, ...]
	group: int
	"""Near matches are in the same group if what is there of the norm, with the labels
	that are there, is isomorphic."""


class NearMatches(NamedTuple):
	"""What :func:`near_matches` finds."""

	num_instances: int
	"""How many sets of vertices have an exact instance of the norm."""
	num_covered: int
	"""How many data vertices are in one."""
	matches: list[NearMatch]
	"""Sorted by vertices and edges. Groups are numbered as they come."""


def is_connected(n: int, edges: Sequence[frozenset[int]]) -> bool:
	"""Whether the vertices ``0 .. n - 1`` hang together by edges with these ends."""
	root = list(range(n))

	def find(x: int) -> int:
		while root[x] != x:
			root[x] = root[root[x]]
			x = root[x]
		return x

	pieces = n
	for ends in edges:
		first, *rest = ends
		for y in rest:
			a, b = find(first), find(y)
			if a != b:
				root[a] = b
				pieces -= 1
	return pieces == 1


def _sorted_labels(g: Graph) -> tuple:
	"""A graph as nested tuples, to compare canonical graphs by."""
	return (
		tuple([tuple(sorted(s)) for s in g.vertex_labels]),
		tuple(
			[
				(False, (), tuple(sorted(e.vertices)), tuple(sorted(e.labels)))
				if isinstance(e, UndirectedEdge)
				else (
					True,
					tuple(sorted(e.tail)),
					tuple(sorted(e.head)),
					tuple(sorted(e.labels)),
				)
				for e in g.edges
			]
		),
	)


def _part_of(
	norm: Graph,
	kept: Sequence[int],
	vertex_labels: Callable[[int], frozenset[int]],
	edge_labels: Callable[[int], frozenset[int]],
	alphabets: Alphabets,
) -> tuple[Graph, list[int]]:
	"""The graph of the ``kept`` edges and their vertices, with new labels, and the
	norm's number of each vertex."""
	xs = sorted({x for k in kept for x in norm.edges[k].all_vertices()})
	new = {x: i for i, x in enumerate(xs)}
	edges = []
	for k in kept:
		h = norm.edges[k]
		if isinstance(h, UndirectedEdge):
			edges.append(UndirectedEdge([new[x] for x in h.vertices], edge_labels(k)))
		else:
			tail, head = [new[x] for x in h.tail], [new[x] for x in h.head]
			edges.append(DirectedEdge(tail, head, edge_labels(k)))
	return Graph(len(xs), edges, [vertex_labels(x) for x in xs], alphabets), xs


class _Step(NamedTuple):
	"""One step of laying a pattern: a vertex, or an edge between laid vertices."""

	is_edge: bool
	item: int
	links: list[tuple[int, int]]
	"""For a vertex, the ``(edge, vertex laid before)`` that lead to it."""
	above: list[int]
	"""For a vertex, those laid before it that must have a smaller data vertex. For an
	edge, the one before it with the same ends and labels, if any."""
	below: list[int]
	"""For a vertex, those that must have a larger one."""


class _Search:
	"""Lays a pattern over the data with a number of label changes."""

	def __init__(self, data: Graph, banned: set[int]) -> None:
		self.data, self.type = data, data.minimal_type()
		self.banned = banned
		self.multi = {p: self.type.labeling(p) is Labeling.MULTI for p in Part}
		self.ends = [edge_ends(e) for e in data.edges]
		self.shapes = [_shape(ends) for ends in self.ends]
		self.count = Counter(data.vertex_labels)

	def differ(self, have: frozenset[int], want: frozenset[int], part: Part) -> int:
		"""How many labels have to change."""
		if self.multi[part]:
			return len(want - have)
		return int(want != have)

	def _plan(self, pattern: Graph, ends) -> list[_Step]:
		"""The order: always a vertex with the most edges to those laid before it, and
		of those one with the rarest label; and each edge once all its vertices are."""
		p = pattern.num_vertices
		pairs = first_way(pattern)
		done: set[int] = set()
		settled: set[int] = set()
		steps = []

		def key(x: int) -> tuple[int, int, int, int]:
			at = pattern.incident_edges(x)
			linked = sum([any(y in done for y, _ in ends[k]) for k in at])
			return (-linked, self.count[pattern.vertex_labels[x]], -len(at), x)

		while len(done) < p:
			x = min([x for x in range(p) if x not in done], key=key)
			links = [
				(k, y)
				for k in pattern.incident_edges(x)
				for y, _ in ends[k]
				if y in done
			]
			above = [a for a, b in pairs if b == x and a in done]
			below = [b for a, b in pairs if a == x and b in done]
			steps.append(_Step(False, x, links, above, below))
			done.add(x)
			for k in pattern.incident_edges(x):
				if k not in settled and all(y in done for y, _ in ends[k]):
					h = pattern.edges[k]
					twins = [
						j
						for j in settled
						if ends[j] == ends[k]
						and pattern.edges[j].part is h.part
						and pattern.edges[j].labels == h.labels
					]
					steps.append(_Step(True, k, [], [max(twins)] if twins else [], []))
					settled.add(k)
		return steps

	def ways(
		self, pattern: Graph, budget: int
	) -> Iterator[tuple[list[int], list[int], int]]:
		"""The vertices and edges of every way with at most ``budget`` label changes,
		and how many it has. The lists are reused."""
		data = self.data
		ends = [edge_ends(e) for e in pattern.edges]
		shapes = [_shape(x) for x in ends]
		role = [dict(x) for x in ends]
		steps = self._plan(pattern, ends)
		f, g = [-1] * pattern.num_vertices, [-1] * pattern.num_edges()
		used: set[int] = set()
		used_edges: set[int] = set()

		def vertices(step: _Step, left: int) -> list[tuple[int, int]]:
			x = step.item
			want = pattern.vertex_labels[x]
			degree = len(pattern.incident_edges(x))
			pool: set[int] | range = range(data.num_vertices)
			if step.links:
				k, y = min(
					step.links, key=lambda link: len(data.incident_edges(f[link[1]]))
				)
				labels, part = pattern.edges[k].labels, pattern.edges[k].part
				here, there = (f[y], role[k][y]), role[k][x]
				pool = {
					v
					for e in data.incident_edges(f[y])
					if data.edges[e].part is part
					and self.shapes[e] == shapes[k]
					and here in self.ends[e]
					and self.differ(data.edges[e].labels, labels, part) <= left
					for v, r in self.ends[e]
					if r == there
				}
			low = max([f[y] for y in step.above], default=-1)
			high = min([f[y] for y in step.below], default=data.num_vertices)
			out = []
			for v in sorted(pool):
				if not low < v < high or v in used or v in self.banned:
					continue
				if len(data.incident_edges(v)) < degree:
					continue
				cost = self.differ(data.vertex_labels[v], want, Part.VERTEX)
				if cost <= left:
					out.append((v, cost))
			return out

		def edges(step: _Step, left: int) -> list[tuple[int, int]]:
			k = step.item
			want = tuple(sorted([(f[x], r) for x, r in ends[k]]))
			h = pattern.edges[k]
			low = g[step.above[0]] if step.above else -1
			out = []
			for e in min([data.incident_edges(v) for v, _ in want], key=len):
				edge = data.edges[e]
				if e <= low or e in used_edges or edge.part is not h.part:
					continue
				if tuple(self.ends[e]) == want:
					cost = self.differ(edge.labels, h.labels, h.part)
					if cost <= left:
						out.append((e, cost))
			return out

		def options(i: int, left: int) -> Iterator[tuple[int, int]]:
			step = steps[i]
			return iter(edges(step, left) if step.is_edge else vertices(step, left))

		left = [budget]
		stack = [options(0, budget)]
		while stack:
			i = len(stack) - 1
			step = steps[i]
			on, taken = (g, used_edges) if step.is_edge else (f, used)
			taken.discard(on[step.item])
			value, cost = next(stack[-1], (-1, 0))
			on[step.item] = value
			if value < 0:
				stack.pop()
				left.pop()
				continue
			if i + 1 == len(steps):
				yield f, g, budget - left[-1] + cost
				continue
			taken.add(value)
			left.append(left[-1] - cost)
			stack.append(options(i + 1, left[-1]))


class _Reading(NamedTuple):
	"""One way to explain a place. The smallest of a place is kept."""

	count: int
	"""How many changes, with the missing vertices."""
	gone: int
	"""How many missing edges: a wrong label explains more than a missing edge."""
	kinds: tuple[int, ...]
	"""Changed vertex, undirected and directed labels, missing vertices, and labels that
	are left. With the count, they give every cost and length."""
	key: tuple
	"""What is there, in canonical form. It does not depend on how the data is
	numbered."""
	vertices: tuple[int, ...]
	edges: tuple[int, ...]


class _Reader:
	"""Works out the readings of near matches."""

	def __init__(self, data: Graph, norm: Graph) -> None:
		self.data, self.norm = data, norm
		self.type = data.minimal_type()
		self.keys: dict[tuple, tuple[tuple[int, ...], tuple]] = {}
		a = data.alphabets
		self.lost = {p: frozenset({a.size(p)}) for p in Part}
		"""A label that marks what has lost every label."""
		self.alphabets = Alphabets(a.vertex + 1, a.undirected + 1, a.directed + 1)

	def read(self, vertices: tuple[int, ...], edges: tuple[int, ...]) -> _Reading:
		changes = changes_of(self.data, self.norm, self.type, vertices, edges)
		known = self.keys.get(changes)
		if known is None:
			known = self.keys[changes] = self._describe(vertices, edges)
		return _Reading(len(changes), edges.count(-1), *known, vertices, edges)

	def _describe(self, vertices, edges) -> tuple[tuple[int, ...], tuple]:
		data, norm, t = self.data, self.norm, self.type

		def there(have: frozenset[int], want: frozenset[int], part: Part):
			if t.labeling(part) is Labeling.MULTI:
				return have & want or self.lost[part]
			return have

		def edge_labels(k: int) -> frozenset[int]:
			h = norm.edges[k]
			return there(data.edges[edges[k]].labels, h.labels, h.part)

		def vertex_labels(x: int) -> frozenset[int]:
			have = data.vertex_labels[vertices[x]]
			return there(have, norm.vertex_labels[x], Part.VERTEX)

		kept = [k for k, e in enumerate(edges) if e >= 0]
		part, xs = _part_of(norm, kept, vertex_labels, edge_labels, self.alphabets)
		changed = dict.fromkeys(Part, 0)
		labels = 0
		for x in xs:
			want = norm.vertex_labels[x]
			labels += len(want)
			changed[Part.VERTEX] += len(want - vertex_labels(x))
		for k in kept:
			h = norm.edges[k]
			labels += len(h.labels)
			changed[h.part] += len(h.labels - edge_labels(k))
		missing = norm.num_vertices - len(xs)
		kinds = (*[changed[p] for p in Part], missing, labels)
		return kinds, _sorted_labels(canonical_graph(part))


def _candidates(
	data: Graph, norm: Graph, max_changes: int, banned: set[int], limit: int | None
) -> dict[frozenset[int], _Reading]:
	"""The best reading of every set of vertices that has a near match."""
	search = _Search(data, banned)
	reader = _Reader(data, norm)
	best: dict[frozenset[int], _Reading] = {}
	seen = set()
	q = norm.num_edges()
	for gone in range(min(max_changes, q - 1) + 1):
		for missing in combinations(range(q), gone):
			kept = [k for k in range(q) if k not in missing]
			pattern, xs = _part_of(
				norm,
				kept,
				lambda x: norm.vertex_labels[x],
				lambda k: norm.edges[k].labels,
				data.alphabets,
			)
			ends = [e.all_vertices() for e in pattern.edges]
			if not is_connected(pattern.num_vertices, ends):
				continue
			key = _sorted_labels(canonical_graph(pattern))
			if key in seen:
				continue
			seen.add(key)
			for f, g, cost in search.ways(pattern, max_changes - gone):
				if gone + cost == 0:
					continue  # an exact instance
				vertices, edges = [-1] * norm.num_vertices, [-1] * q
				for x, v in zip(xs, f, strict=True):
					vertices[x] = v
				for k, e in zip(kept, g, strict=True):
					edges[k] = e
				place = frozenset(f)
				reading = reader.read(tuple(vertices), tuple(edges))
				old = best.get(place)
				if old is None and len(best) == limit:
					raise AnomalyError(f"the norm has more than {limit} near matches")
				if old is None or reading < old:
					best[place] = reading
	return best


def choose(
	instances: Sequence[frozenset[int]], best: dict[frozenset[int], _Reading]
) -> list[_Reading]:
	"""Keep one near match where one lies within another: the one with the fewest
	changes, or the larger one if they have as many. Exact ``instances`` have none.

	They are gone through from the fewest changes to the most and from large to small,
	and one is kept unless it contains, or is contained in, one that was kept before.
	"""
	order = [(0, -len(s), s, None) for s in instances]
	order += [(r.count, -len(s), s, r) for s, r in best.items()]
	order.sort(key=lambda item: item[:2])
	common = Counter(v for item in order for v in item[2])
	through: dict[int, list[frozenset[int]]] = {}
	"""The kept sets by each of their vertices."""
	led: dict[int, list[frozenset[int]]] = {}
	"""The kept sets by their rarest vertex."""
	out = []
	for _, _, s, reading in order:
		rarest = min(s, key=lambda v: (common[v], v))
		if any(s <= t for t in through.get(rarest, ())):
			continue
		if any(t <= s for v in s for t in led.get(v, ())):
			continue
		for v in s:
			through.setdefault(v, []).append(s)
		led.setdefault(rarest, []).append(s)
		if reading is not None:
			out.append(reading)
	return out


def near_matches(
	data: Graph, norm: Graph, max_changes: int, overlap: bool, limit: int | None
) -> NearMatches:
	"""The near matches of ``norm`` (already checked) with at most ``max_changes``
	missing edges and changed labels, one for each place.

	Unless ``overlap``, they share no vertex with an exact instance.
	"""
	instances = sorted(
		{frozenset(x.vertices) for x in _find_instances(data, norm, limit)}, key=sorted
	)
	covered = set().union(*instances)
	banned = set() if overlap else covered
	best = _candidates(data, norm, max_changes, banned, limit)
	chosen = choose(instances if overlap else [], best)
	chosen.sort(key=lambda r: (r.vertices, r.edges))
	groups: dict[tuple, int] = {}
	return NearMatches(
		len(instances),
		len(covered),
		[
			NearMatch(r.vertices, r.edges, groups.setdefault(r.key, len(groups)))
			for r in chosen
		],
	)

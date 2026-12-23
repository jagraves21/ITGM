"""Finding the instances of a pattern in a graph.

:func:`find_instances` lays the pattern's vertices over data vertices one at a
time, each next to one already laid where the pattern allows, and backs up when
an edge of the pattern has no matching edge in the data. It finds every instance,
of any graph type. There can be very many, so it stops at a limit.

:func:`complete_instance` finds the edges of one instance from its vertices.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Sequence
from itertools import islice

from itgm import _backend
from itgm.compression.instances import Instance, _labels_fit, check_pattern
from itgm.errors import CompressionError
from itgm.graphs.edges import Edge, UndirectedEdge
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
		self.at: dict[tuple, list[int]] = defaultdict(list)
		identity = range(data.num_vertices)
		for i, edge in enumerate(data.edges):
			self.at[_image(edge, identity)].append(i)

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


class _Plan:
	"""The order in which to lay the pattern's vertices, and what to check."""

	def __init__(self, m: _Matcher) -> None:
		data, pattern = m.data, m.pattern
		p = pattern.num_vertices
		ends = [e.all_vertices() for e in pattern.edges]
		near = [
			set().union(*(ends[k] for k in pattern.incident_edges(x))) - {x}
			for x in range(p)
		]
		self.fits: list[dict[int, None]] = []
		"""For each pattern vertex, the data vertices with fitting labels and
		enough edges, in order."""
		by_need: dict[tuple, dict[int, None]] = {}
		for x in range(p):
			labels, degree = pattern.vertex_labels[x], len(pattern.incident_edges(x))
			if (labels, degree) not in by_need:
				by_need[labels, degree] = {
					v: None
					for v in range(data.num_vertices)
					if len(data.incident_edges(v)) >= degree
					and _labels_fit(
						data.vertex_labels[v], labels, m.type.vertex_labeling
					)
				}
			self.fits.append(by_need[labels, degree])

		self.order: list[int] = []
		self.links: list[list[int]] = []
		"""For each place in the order, the vertices before it that share an edge
		with it."""
		self.ready: list[list[int]] = []
		"""For each place, the pattern edges whose last vertex is laid there."""
		done: set[int] = set()
		left = set(range(p))
		linked = [0] * p
		while left:
			x = min(
				left,
				key=lambda x: (-linked[x], len(self.fits[x]), -len(near[x]), x),
			)
			left.remove(x)
			done.add(x)
			self.order.append(x)
			self.links.append(sorted(near[x] & done))
			self.ready.append([k for k in pattern.incident_edges(x) if ends[k] <= done])
			for y in near[x]:
				linked[y] += 1


def _mappings(m: _Matcher) -> Iterator[list[int]]:
	"""Every one-to-one map of the pattern's vertices to data vertices under which
	each pattern edge has a matching data edge. The list yielded is reused."""
	data, plan = m.data, _Plan(m)
	p = len(plan.order)
	neighbors: dict[int, frozenset[int]] = {}
	f = [-1] * p
	used: set[int] = set()

	def near(v: int) -> frozenset[int]:
		if v not in neighbors:
			edges = data.incident_edges(v)
			neighbors[v] = frozenset(
				w for e in edges for w in data.edges[e].all_vertices()
			)
		return neighbors[v]

	def pool(place: int) -> Iterator[int]:
		allowed = plan.fits[plan.order[place]]
		links = plan.links[place]
		if not links:
			return iter(allowed)
		sets = sorted((near(f[y]) for y in links), key=len)
		shared = sets[0].intersection(*sets[1:])
		return iter(sorted(v for v in shared if v in allowed))

	stack = [pool(0)]
	while stack:
		place = len(stack) - 1
		x = plan.order[place]
		used.discard(f[x])
		f[x] = -1
		for v in stack[-1]:
			if v in used:
				continue
			f[x] = v
			if all(m.edges(k, f) for k in plan.ready[place]):
				break
		else:
			f[x] = -1
			stack.pop()
			continue
		if place + 1 == p:
			yield f
		else:
			used.add(v)
			stack.append(pool(place + 1))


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
	found: dict[tuple, tuple] = {}
	for f in _mappings(m):
		vertices = tuple(f)
		on = frozenset(f)
		for edges in m.assignments(f):
			way = (vertices, edges)
			key = way if m.every_way else (on, frozenset(edges))
			old = found.get(key)
			if old is None:
				if len(found) == limit:
					raise CompressionError(
						f"the pattern has more than {limit} instances"
					)
				found[key] = way
			elif way < old:
				found[key] = way
	return [Instance(*way) for way in sorted(found.values())]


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

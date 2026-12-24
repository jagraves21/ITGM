"""Extending a pattern by one edge, and collecting the instances of the result.

An instance of a pattern is a set of data edges whose graph is isomorphic to it.
From a complete instance list, :meth:`Extender.extensions` finds every place where
some instance has one more data edge, groups the places into orbits, and gives one
:class:`Extension` for each orbit. Its instance list, which is complete too, is
collected only when asked for, so a pattern that is already known costs no more
than building its graph.
"""

from __future__ import annotations

from array import array
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from functools import cached_property

from itgm.errors import MiningError
from itgm.graphs.edges import DirectedEdge, Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Labeling
from itgm.graphs.labels import Part
from itgm.mining.places import (
	BOTH,
	HEAD,
	TAIL,
	Ends,
	Permutation,
	Place,
	edge_ends,
	lookup_generators,
	move_ends,
	move_place,
	orbit,
)
from itgm.mining.store import InstanceList


def _numbered(values: Sequence) -> tuple[list, list[int]]:
	"""The distinct values in order, and each value's number among them."""
	distinct = sorted(set(values))
	number = {value: i for i, value in enumerate(distinct)}
	return distinct, [number[value] for value in values]


class Extender:
	"""Finds the extensions of patterns in one data graph."""

	def __init__(self, data: Graph) -> None:
		t = data.minimal_type()
		if any(t.labeling(part) is Labeling.MULTI for part in Part):
			raise MiningError("mining multi-labeled graphs is not supported yet")
		self.data = data
		self.ends: list[Ends] = [edge_ends(e) for e in data.edges]
		self.incident = [
			frozenset(data.incident_edges(v)) for v in range(data.num_vertices)
		]
		# Edges of one kind have the same directedness and labels.
		self.kinds, self.kind = _numbered(
			[(isinstance(e, DirectedEdge), tuple(sorted(e.labels))) for e in data.edges]
		)
		self.labels, self.label = _numbered(
			[tuple(sorted(labels)) for labels in data.vertex_labels]
		)

	# -- the smallest patterns ----------------------------------------------------

	def single_vertices(self) -> Iterator[tuple[Graph, InstanceList]]:
		"""The patterns with one vertex and no edge."""
		found = defaultdict(list)
		for v, label in enumerate(self.label):
			found[label].append(v)
		for label in sorted(found):
			graph = Graph(1, (), [self.labels[label]], self.data.alphabets)
			yield graph, InstanceList(1, 0, ((v,) for v in found[label]))

	def single_edges(self) -> Iterator[tuple[Graph, InstanceList]]:
		"""The patterns with one edge."""
		found = defaultdict(list)
		for e in range(self.data.num_edges()):
			(kind, _, outside), new = self.place(e, {})
			found[kind, outside].append((*new, e))
		for (kind, outside), rows in sorted(found.items()):
			n = len(outside)
			edge = self._edge(kind, [(x, role) for x, (role, _) in enumerate(outside)])
			labels = [self.labels[label] for _, label in outside]
			graph = Graph(n, [edge], labels, self.data.alphabets)
			yield graph, InstanceList(n, 1, rows)

	# -- extensions ---------------------------------------------------------------

	def place(self, e: int, at: Mapping[int, int]) -> tuple[Place, list[int]]:
		"""The place of data edge ``e`` next to an instance that has pattern vertex
		``at[v]`` at data vertex ``v``, and the data vertices ``e`` adds, in the order
		the place lists them."""
		inside, outside = [], []
		for v, role in self.ends[e]:
			if v in at:
				inside.append((at[v], role))
			else:
				outside.append((role, self.label[v], v))
		if len(inside) > 1:
			inside.sort()
		if len(outside) > 1:
			outside.sort()
		place = (
			self.kind[e],
			tuple(inside),
			tuple([(role, label) for role, label, _ in outside]),
		)
		return place, [v for _, _, v in outside]

	def _around(self, vertices: Sequence[int]) -> frozenset[int]:
		incident = self.incident
		return incident[vertices[0]].union(*[incident[v] for v in vertices[1:]])

	def count(self, instances: InstanceList) -> int:
		"""In how many ways one edge can be added to one of the instances. A pattern's
		extensions have at most this many instances together."""
		return sum(
			len(self._around(vertices)) - len(edges)
			for vertices, edges in instances.rows()
		)

	def extensions(
		self,
		pattern: Graph,
		instances: InstanceList,
		generators: Sequence[Permutation],
	) -> Iterator[Extension]:
		"""Every pattern made by adding one edge to an instance, once for each orbit
		of places, in a fixed order.

		``instances`` must be all the instances of ``pattern``, and ``generators``
		must generate its automorphisms.
		"""
		found: dict[Place, array] = defaultdict(lambda: array("i"))
		for i, (vertices, edges) in enumerate(instances.rows()):
			at = {v: x for x, v in enumerate(vertices)}
			for e in self._around(vertices).difference(edges):
				found[self.place(e, at)[0]].extend((i, e))
		parent = _Parent(self, pattern, instances, generators)
		# An orbit goes by its smallest place, whether an instance shows that place or
		# not, so that neither the order nor the patterns built depend on which
		# embeddings are stored.
		orbits: dict[Place, dict[Place, array]] = {}
		while found:
			reached = orbit(next(iter(found)), generators, parent.size, move_place)
			orbits[min(reached)] = {p: found.pop(p) for p in reached if p in found}
		for place in sorted(orbits):
			reached = orbit(place, generators, parent.size, move_place)
			yield Extension(parent, place, reached, orbits.pop(place))

	def _edge(self, kind: int, ends: Sequence[tuple[int, int]]) -> Edge:
		directed, labels = self.kinds[kind]
		if not directed:
			return UndirectedEdge([x for x, _ in ends], labels)
		return DirectedEdge(
			[x for x, role in ends if role in (TAIL, BOTH)],
			[x for x, role in ends if role in (HEAD, BOTH)],
			labels,
		)


class _Parent:
	"""A pattern being extended, and what its extensions share."""

	def __init__(
		self,
		extender: Extender,
		pattern: Graph,
		instances: InstanceList,
		generators: Sequence[Permutation],
	) -> None:
		self.extender, self.pattern = extender, pattern
		self.size = pattern.num_vertices
		self.instances, self.generators = instances, generators
		self.edges = [(e.part, e.labels, edge_ends(e)) for e in pattern.edges]

	@cached_property
	def lookup(self) -> dict[tuple[int, ...], int]:
		"""The number of each instance, by its sorted edges."""
		return {
			tuple(sorted(edges)): i
			for i, (_, edges) in enumerate(self.instances.rows())
		}

	def moved_edges(self, a: Permutation) -> list[int]:
		"""Where automorphism ``a`` sends each pattern edge. Parallel edges with the
		same labels are taken in order."""
		where = defaultdict(list)
		for k, key in enumerate(self.edges):
			where[key].append(k)
		taken = {key: iter(ks) for key, ks in where.items()}
		return [
			next(taken[part, labels, move_ends(ends, a)])
			for part, labels, ends in self.edges
		]


class Extension:
	"""The pattern made by adding one edge at a place, or at an equivalent one."""

	def __init__(
		self,
		parent: _Parent,
		place: Place,
		reached: Mapping[Place, Permutation],
		found: Mapping[Place, array],
	) -> None:
		self._parent, self.place = parent, place
		self._reached, self._found = reached, found

	@cached_property
	def graph(self) -> Graph:
		"""The pattern: the parent's vertices and edges, then the new ones."""
		parent, x = self._parent.pattern, self._parent.extender
		kind, inside, outside = self.place
		n = parent.num_vertices
		new = [(n + i, role) for i, (role, _) in enumerate(outside)]
		return Graph(
			n + len(outside),
			[*parent.edges, x._edge(kind, [*inside, *new])],
			[*parent.vertex_labels, *(x.labels[label] for _, label in outside)],
			parent.alphabets,
		)

	def collect(self) -> InstanceList:
		"""All the instances of the pattern."""
		parent, x = self._parent, self._parent.extender
		rows: dict[tuple[int, ...], tuple[int, ...]] = {}
		for place, pairs in self._found.items():
			a = self._reached[place]
			moved = parent.moved_edges(a)
			for j in range(0, len(pairs), 2):
				i, e = pairs[j], pairs[j + 1]
				vertices, edges = parent.instances.row(i)
				key = tuple(sorted((*edges, e)))
				if key in rows:
					continue
				new = x.place(e, {v: y for y, v in enumerate(vertices)})[1]
				rows[key] = (
					*[vertices[y] for y in a],
					*new,
					*[edges[k] for k in moved],
					e,
				)
		graph = self.graph
		return InstanceList(
			graph.num_vertices,
			graph.num_edges(),
			(rows[key] for key in sorted(rows)),
		)

	def lookup_generators(self, instances: InstanceList) -> list[Permutation]:
		"""Generators of the pattern's automorphisms, found by looking up what is left
		of one of its ``instances`` without each of its edges."""
		parent, x = self._parent, self._parent.extender
		embedding, edges = instances.row(0)

		def others():
			for e in edges[:-1]:
				rest = tuple(sorted([y for y in edges if y != e]))
				i = parent.lookup.get(rest)
				if i is not None:
					vertices = parent.instances.row(i)[0]
					where, new = x.place(e, {v: y for y, v in enumerate(vertices)})
					yield where, vertices, new

		return lookup_generators(
			self.place,
			self._reached,
			parent.generators,
			parent.size,
			embedding,
			others(),
		)

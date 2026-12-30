"""Extending a pattern by one step, and collecting the instances of the result.

An instance of a pattern is a set of data edges, with one label chosen for each
label of the pattern where the data has several (see :class:`Extender`), whose graph
is isomorphic to the pattern. A *step* adds one edge, with one label on it and on
each vertex it brings in, or one more label to a vertex or an edge in multi-labeled
data. The *size* of a pattern is its number of edges plus its labels beyond the first
of each vertex and edge, so a step adds 1.

From a complete instance list, :meth:`Extender.extensions` finds every place where
some instance can take one more step, groups the places into orbits, and gives one
:class:`Extension` for each orbit. Its instance list, which is complete too, is
collected only when asked for, so a pattern that is already known costs no more
than building its graph.
"""

from __future__ import annotations

from array import array
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import cached_property
from itertools import product
from math import prod

from itgm.codes.permutations import Permutation
from itgm.graphs.edges import (
	BOTH,
	HEAD,
	MEMBER,
	TAIL,
	DirectedEdge,
	Edge,
	Ends,
	UndirectedEdge,
	edge_ends,
)
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Labeling
from itgm.graphs.labels import Part
from itgm.mining.places import (
	EDGE_LABEL,
	VERTEX_LABEL,
	Place,
	lookup_generators,
	move_ends,
	move_place,
	orbit,
)
from itgm.mining.store import InstanceList

Key = tuple[int, ...]
"""What identifies an instance; see :meth:`Extender.key`."""

Step = tuple[int, int, tuple]
"""``(kind, element, detail)``: a step in the data. For a new edge, ``kind`` is the
place's kind, ``element`` the data edge and ``detail`` the sorted ``(role, label
number, data vertex)`` of its new vertices. For a new label, ``kind`` is
``VERTEX_LABEL`` or ``EDGE_LABEL``, ``element`` the data vertex or edge, and
``detail`` is ``(label,)``."""


class Extender:
	"""Finds the extensions of patterns in one data graph.

	In a multi-labeled part of the data, a pattern may use only some of an element's
	labels, but at least one. The same edges can then hold instances of several
	patterns, or several instances of one, that differ in the labels they use.
	"""

	def __init__(self, data: Graph, from_vertices: bool = False) -> None:
		"""``from_vertices`` says that patterns without edges get edges too. Without
		it, they only get labels, because the search has the single edges anyway."""
		t = data.minimal_type()
		self.data, self.from_vertices = data, from_vertices
		self.multi = any(t.labeling(part) is Labeling.MULTI for part in Part)
		self.ends: list[Ends] = [edge_ends(e) for e in data.edges]
		self.incident = [
			frozenset(data.incident_edges(v)) for v in range(data.num_vertices)
		]

		def single(labels: frozenset[int], part: Part) -> list[tuple[int, ...]]:
			"""The label sets that an element can have when it is new."""
			if t.labeling(part) is Labeling.MULTI:
				return [(label,) for label in sorted(labels)]
			return [tuple(labels)]

		# Edges of one kind have the same directedness and labels.
		kinds = [
			[(isinstance(e, DirectedEdge), x) for x in single(e.labels, e.part)]
			for e in data.edges
		]
		labels = [single(x, Part.VERTEX) for x in data.vertex_labels]
		self.kinds = sorted({x for xs in kinds for x in xs})
		self.labels = sorted({x for xs in labels for x in xs})
		self.kind_number = {x: i for i, x in enumerate(self.kinds)}
		self.label_number = {x: i for i, x in enumerate(self.labels)}
		self.edge_kinds = [[self.kind_number[x] for x in xs] for xs in kinds]
		self.vertex_labels = [[self.label_number[x] for x in xs] for xs in labels]

		# Keys number the edges first, then the vertices, then each label of the
		# vertices and edges that have several.
		m, n = data.num_edges(), data.num_vertices
		self._first_vertex, number = m, m + n
		self._vertex_tokens: list[dict[int, int]] = []
		self._edge_tokens: list[dict[int, int]] = []
		for tokens, sets in (
			(self._vertex_tokens, data.vertex_labels),
			(self._edge_tokens, [e.labels for e in data.edges]),
		):
			for x in sets:
				several = sorted(x) if len(x) > 1 else []
				tokens.append({label: number + i for i, label in enumerate(several)})
				number += len(several)

	# -- the smallest patterns ----------------------------------------------------

	def single_vertices(self) -> Iterator[tuple[Graph, InstanceList]]:
		"""The patterns with one vertex, at most one label and no edge."""
		found = defaultdict(list)
		for v, labels in enumerate(self.vertex_labels):
			for label in labels:
				found[label].append(v)
		for label in sorted(found):
			graph = Graph(1, (), [self.labels[label]], self.data.alphabets)
			yield graph, InstanceList(1, 0, ((v,) for v in found[label]))

	def single_edges(self) -> Iterator[tuple[Graph, InstanceList]]:
		"""The patterns with one edge and at most one label on each element."""
		found = defaultdict(list)
		for e in range(self.data.num_edges()):
			for (kind, _, outside), new in self._new_edges(e, {}):
				found[kind, outside].append((*new, e))
		for (kind, outside), rows in sorted(found.items()):
			n = len(outside)
			edge = self._edge(kind, [(x, role) for x, (role, _) in enumerate(outside)])
			labels = [self.labels[label] for _, label in outside]
			graph = Graph(n, [edge], labels, self.data.alphabets)
			if self.multi:
				keyed = KeyMaker(self, graph)
				rows.sort(key=lambda row: keyed(row[:-1], row[-1:]))
			yield graph, InstanceList(n, 1, rows)

	# -- instances ----------------------------------------------------------------

	def key(self, pattern: Graph, vertices: Sequence[int], edges: Sequence[int]) -> Key:
		"""What identifies an instance: its edges, or its vertex if it has none, and
		which labels it uses of the elements that have several, as sorted numbers.

		Two instances of any patterns are the same exactly when their keys are equal.
		"""
		return KeyMaker(self, pattern)(vertices, edges)

	def undo(
		self, pattern: Graph, vertices: Sequence[int], edges: Sequence[int]
	) -> Iterator[tuple[Key, Step]]:
		"""Every way to take one step back from an instance: the key of what is left,
		and the step. What is left may not be connected; no instance has its key then.
		"""
		key = self.key(pattern, vertices, edges)

		def without(*gone: int | None) -> Key:
			return tuple([x for x in key if x not in gone])

		for x, v in enumerate(vertices):
			labels = pattern.vertex_labels[x]
			if len(labels) > 1:
				for label in sorted(labels):
					yield (
						without(self._vertex_tokens[v][label]),
						(VERTEX_LABEL, v, (label,)),
					)
		for k, e in enumerate(edges):
			edge = pattern.edges[k]
			if len(edge.labels) > 1:
				for label in sorted(edge.labels):
					yield (
						without(self._edge_tokens[e][label]),
						(EDGE_LABEL, e, (label,)),
					)
				continue
			if len(edges) == 1:
				if self.from_vertices:
					yield from self._to_vertices(pattern, vertices, e, without)
				continue
			# The vertices that only this edge touches go with it.
			gone = [e, *(self._edge_tokens[e].get(x) for x in edge.labels)]
			new = []
			for x, role in edge_ends(edge):
				if len(pattern.incident_edges(x)) > 1:
					continue
				labels, v = tuple(pattern.vertex_labels[x]), vertices[x]
				if len(labels) > 1:
					break  # more than one step
				new.append((role, self.label_number[labels], v))
				gone += [self._vertex_tokens[v].get(label) for label in labels]
			else:
				kind = self.kind_number[
					isinstance(edge, DirectedEdge), tuple(edge.labels)
				]
				yield without(*gone), (kind, e, tuple(sorted(new)))

	def _to_vertices(
		self,
		pattern: Graph,
		vertices: Sequence[int],
		e: int,
		without: Callable[..., Key],
	) -> Iterator[tuple[Key, Step]]:
		"""The same for the only edge of a pattern, which can leave each of its
		vertices."""
		edge = pattern.edges[0]
		ends = edge_ends(edge)
		kind = self.kind_number[isinstance(edge, DirectedEdge), tuple(edge.labels)]
		for left, _ in ends:
			new, gone = [], [e, *(self._edge_tokens[e].get(x) for x in edge.labels)]
			for x, role in ends:
				if x == left:
					continue
				labels, v = tuple(pattern.vertex_labels[x]), vertices[x]
				if len(labels) > 1:
					break  # more than one step
				new.append((role, self.label_number[labels], v))
				gone += [self._vertex_tokens[v].get(label) for label in labels]
			else:
				# Without an edge, the key has the vertex.
				rest = (self._first_vertex + vertices[left], *without(*gone))
				yield rest, (kind, e, tuple(sorted(new)))

	# -- extensions ---------------------------------------------------------------

	def _new_edges(
		self, e: int, at: Mapping[int, int]
	) -> Iterator[tuple[Place, list[int]]]:
		"""The places of data edge ``e`` next to an instance that has pattern vertex
		``at[v]`` at data vertex ``v``, one for each choice of labels, and the data
		vertices ``e`` adds, in the order the place lists them."""
		inside, outside = [], []
		for v, role in self.ends[e]:
			if v in at:
				inside.append((at[v], role))
			else:
				outside.append((role, v))
		if len(inside) > 1:
			inside.sort()
		ends = tuple(inside)
		if not self.multi:
			new = [(role, self.vertex_labels[v][0], v) for role, v in outside]
			new.sort()
			labels = tuple([(role, label) for role, label, _ in new])
			yield (self.edge_kinds[e][0], ends, labels), [v for _, _, v in new]
			return
		for choice in product(*(self.vertex_labels[v] for _, v in outside)):
			new = sorted(
				(role, label, v)
				for (role, v), label in zip(outside, choice, strict=True)
			)
			labels = tuple([(role, label) for role, label, _ in new])
			for kind in self.edge_kinds[e]:
				yield (kind, ends, labels), [v for _, _, v in new]

	def _around(self, vertices: Sequence[int]) -> frozenset[int]:
		incident = self.incident
		return incident[vertices[0]].union(*[incident[v] for v in vertices[1:]])

	def count_edges(self) -> int:
		"""How many instances the patterns of :meth:`single_edges` have together."""
		return sum(
			len(self.edge_kinds[e]) * prod(len(self.vertex_labels[v]) for v, _ in ends)
			for e, ends in enumerate(self.ends)
		)

	def count(self, pattern: Graph, instances: InstanceList) -> int:
		"""In how many ways one step can be added to one of the instances. A pattern's
		extensions have at most this many instances together."""
		if not self.multi:
			if not (pattern.edges or self.from_vertices):
				return 0
			return sum(
				len(self._around(vertices)) - len(edges)
				for vertices, edges in instances.rows()
			)
		total = 0
		used = sum(len(x) for x in pattern.vertex_labels)
		used += sum(len(e.labels) for e in pattern.edges)
		for vertices, edges in instances.rows():
			total += sum(len(self.data.vertex_labels[v]) for v in vertices) - used
			total += sum(len(self.data.edges[e].labels) for e in edges)
			if edges or self.from_vertices:
				for e in self._around(vertices).difference(edges):
					total += len(self.edge_kinds[e]) * prod(
						len(self.vertex_labels[v])
						for v, _ in self.ends[e]
						if v not in vertices
					)
		return total

	def extensions(self, parent: Parent) -> Iterator[Extension]:
		"""Every pattern made by adding one step to an instance of ``parent``, once for
		each orbit of places, in a fixed order. Unless ``from_vertices``, a pattern
		without edges only gets labels."""
		pattern, generators = parent.graph, parent.generators
		# At each place, the number of the instance and then the new edge and its new
		# vertices, or the pattern edge that gets a label.
		found: dict[Place, array] = defaultdict(lambda: array("i"))
		for i, (vertices, edges) in enumerate(parent.instances.rows()):
			if edges or self.from_vertices:
				at = {v: x for x, v in enumerate(vertices)}
				# In order, so that the embeddings do not depend on that of a set.
				for e in sorted(self._around(vertices).difference(edges)):
					for place, new in self._new_edges(e, at):
						found[place].extend((i, e, *new))
			if self.multi:
				for x, v in enumerate(vertices):
					if tokens := self._vertex_tokens[v]:
						for label in sorted(tokens.keys() - pattern.vertex_labels[x]):
							place = (VERTEX_LABEL, ((x, MEMBER),), (label,))
							found[place].append(i)
				for k, e in enumerate(edges):
					if tokens := self._edge_tokens[e]:
						for label in sorted(tokens.keys() - pattern.edges[k].labels):
							found[parent.edge_label_place(k, label)].extend((i, k))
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


class KeyMaker:
	"""Makes the keys of one pattern's instances."""

	def __init__(self, extender: Extender, pattern: Graph) -> None:
		self._x = extender
		self._vertex_labels = self._edge_labels = ()
		if extender.multi:
			self._vertex_labels = [
				(x, label)
				for x, labels in enumerate(pattern.vertex_labels)
				for label in labels
			]
			self._edge_labels = [
				(k, label) for k, e in enumerate(pattern.edges) for label in e.labels
			]

	def __call__(self, vertices: Sequence[int], edges: Sequence[int]) -> Key:
		x = self._x
		key = list(edges) or [x._first_vertex + vertices[0]]
		for y, label in self._vertex_labels:
			if tokens := x._vertex_tokens[vertices[y]]:
				key.append(tokens[label])
		for k, label in self._edge_labels:
			if tokens := x._edge_tokens[edges[k]]:
				key.append(tokens[label])
		key.sort()
		return tuple(key)


class Parent:
	"""A pattern being extended, and what its extensions share.

	``instances`` must be all the instances of the pattern ``graph``, and
	``generators`` must generate its automorphisms.
	"""

	def __init__(
		self,
		extender: Extender,
		graph: Graph,
		instances: InstanceList,
		generators: Sequence[Permutation],
	) -> None:
		self.extender, self.graph = extender, graph
		self.size = graph.num_vertices
		self.instances, self.generators = instances, generators
		self._edges = [
			(
				edge_ends(e),
				(isinstance(e, DirectedEdge), tuple(sorted(e.labels))),
			)
			for e in graph.edges
		]

	@cached_property
	def lookup(self) -> dict[Key, int]:
		"""The number of each instance, by its key."""
		key = KeyMaker(self.extender, self.graph)
		return {key(*row): i for i, row in enumerate(self.instances.rows())}

	def edge_label_place(self, k: int, label: int) -> Place:
		"""The place that adds ``label`` to pattern edge ``k``."""
		ends, (directed, labels) = self._edges[k]
		return (EDGE_LABEL, ends, (directed, labels, label))

	def first_edge(self, place: Place) -> int:
		"""The first pattern edge that an ``EDGE_LABEL`` place can stand for."""
		_, ends, (directed, labels, _) = place
		return self._edges.index((ends, (directed, labels)))

	def place_of(self, step: Step, i: int) -> Place:
		"""The place of ``step``, which must fit instance ``i``, read through the
		instance's embedding."""
		kind, element, detail = step
		vertices, edges = self.instances.row(i)
		if kind == EDGE_LABEL:
			return self.edge_label_place(edges.index(element), *detail)
		at = {v: x for x, v in enumerate(vertices)}
		if kind == VERTEX_LABEL:
			return (kind, ((at[element], MEMBER),), detail)
		ends = self.extender.ends[element]
		inside = sorted((at[v], role) for v, role in ends if v in at)
		return (kind, tuple(inside), tuple((role, label) for role, label, _ in detail))

	def moved_edges(self, a: Permutation) -> list[int]:
		"""Where automorphism ``a`` sends each pattern edge. Parallel edges with the
		same labels are taken in order."""
		where = defaultdict(list)
		for k, key in enumerate(self._edges):
			where[key].append(k)
		taken = {key: iter(ks) for key, ks in where.items()}
		return [next(taken[move_ends(ends, a), kind]) for ends, kind in self._edges]


class Extension:
	"""The pattern made by adding one step at a place, or at an equivalent one."""

	def __init__(
		self,
		parent: Parent,
		place: Place,
		reached: Mapping[Place, Permutation],
		found: Mapping[Place, array],
	) -> None:
		self.parent, self.place = parent, place
		self.reached = reached
		"""The orbit of the place."""
		self._found = found

	@cached_property
	def graph(self) -> Graph:
		"""The pattern: the parent's vertices and edges, then the new ones."""
		parent, x = self.parent.graph, self.parent.extender
		kind, inside, outside = self.place
		vertex_labels, edges = list(parent.vertex_labels), list(parent.edges)
		if kind == VERTEX_LABEL:
			vertex_labels[inside[0][0]] |= {*outside}
		elif kind == EDGE_LABEL:
			k = self.parent.first_edge(self.place)
			e, labels = edges[k], edges[k].labels | {outside[-1]}
			if isinstance(e, UndirectedEdge):
				edges[k] = UndirectedEdge(e.vertices, labels)
			else:
				edges[k] = DirectedEdge(e.tail, e.head, labels)
		else:
			n = parent.num_vertices
			new = [(n + i, role) for i, (role, _) in enumerate(outside)]
			edges.append(x._edge(kind, [*inside, *new]))
			vertex_labels += [x.labels[label] for _, label in outside]
		return Graph(len(vertex_labels), edges, vertex_labels, parent.alphabets)

	@property
	def _width(self) -> int:
		"""How many numbers a record of a found place takes."""
		kind, _, outside = self.place
		return {VERTEX_LABEL: 1, EDGE_LABEL: 2}.get(kind, 2 + len(outside))

	@property
	def num_found(self) -> int:
		"""How many steps give an instance, which is what :meth:`collect` goes through.
		There are at least as many as instances."""
		return sum(map(len, self._found.values())) // self._width

	def _rows(self) -> Iterator[tuple[tuple[int, ...], tuple[int, ...]]]:
		"""The vertices and edges of the instances, some of them more than once."""
		parent = self.parent
		kind, width = self.place[0], self._width
		for place, records in self._found.items():
			a = self.reached[place]
			moved = parent.moved_edges(a)
			if kind == EDGE_LABEL:
				first = parent.first_edge(self.place)
			for j in range(0, len(records), width):
				i, *new = records[j : j + width]
				vertices, edges = parent.instances.row(i)
				to = moved
				if kind == EDGE_LABEL and moved[first] != new[0]:
					# Of parallel edges, the one that gets the label.
					to = list(moved)
					other = to.index(new[0])
					to[first], to[other] = to[other], to[first]
				vertices = tuple([vertices[y] for y in a])
				edges = tuple([edges[k] for k in to])
				if kind >= 0:
					e, *ends = new
					vertices, edges = (*vertices, *ends), (*edges, e)
				yield vertices, edges

	def vertices(self) -> list[tuple[int, ...]]:
		"""The data vertices of the instances, without collecting them. Some of the
		instances can be there more than once."""
		return [vertices for vertices, _ in self._rows()]

	def one_key(self) -> Key:
		"""The key of one instance, without collecting them."""
		return self.parent.extender.key(self.graph, *next(self._rows()))

	def collect(self) -> InstanceList:
		"""All the instances of the pattern."""
		graph = self.graph
		key = KeyMaker(self.parent.extender, graph)
		rows: dict[Key, tuple] = {}
		for row in self._rows():
			rows.setdefault(key(*row), row)
		return InstanceList(
			graph.num_vertices,
			graph.num_edges(),
			((*rows[k][0], *rows[k][1]) for k in sorted(rows)),
		)

	def lookup_generators(self, instances: InstanceList) -> list[Permutation]:
		"""Generators of the pattern's automorphisms, found by looking up what is left
		of one of its ``instances`` after each step back."""
		parent = self.parent
		vertices, edges = instances.row(0)

		def others():
			for rest, step in parent.extender.undo(self.graph, vertices, edges):
				i = parent.lookup.get(rest)
				if i is not None:
					new = [v for _, _, v in step[2]] if step[0] >= 0 else []
					yield parent.place_of(step, i), parent.instances.row(i)[0], new

		return lookup_generators(
			self.place,
			self.reached,
			parent.generators,
			parent.size,
			vertices,
			others(),
		)

"""Recognizing a pattern that the search has reached before.

The same pattern can be built in several ways, by taking its steps in different
orders. A :class:`DuplicateCheck` keeps what it needs about the patterns of the
size being built and says whether an extension gives one of them. Every check gives
the same answers; they differ in time and memory.

=================  ==========================================================
``duplicates=``    How it decides
=================  ==========================================================
``"canonical"``    compares canonical forms
``"isomorphism"``  tests the new pattern against the known patterns with the
                   same counts, labels and degrees, one at a time
``"smallest"``     compares the patterns' smallest instances
``"lookup"``       looks up one instance of the new pattern among all the
                   instances of the known ones
``"backward"``     takes one step back from an instance of each known
                   pattern, and looks up what is left among the instances of
                   the pattern being extended
=================  ==========================================================

The last three use no isomorphism test. Every instance belongs to exactly one
pattern, so two patterns that share an instance are the same. Recognizing a pattern
by a shared instance was published by C. Borgelt and M. Fiedler, "Graph Mining:
Repository vs. Canonical Form" (2007), https://borgelt.net/papers/gfkl_07.pdf. They
rely on complete instance lists, which :mod:`~itgm.mining.extend` keeps.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter, defaultdict

from itgm import _backend
from itgm.codes.canonical import canonical_graph
from itgm.errors import CompressionError
from itgm.graphs.graph import Graph
from itgm.mining.extend import Extension, Key, KeyMaker, Parent, Step
from itgm.mining.places import Place, edge_ends
from itgm.mining.store import InstanceList


class DuplicateCheck(ABC):
	"""The patterns of one size found so far.

	For each pattern being extended, the search calls :meth:`start`. For each of its
	extensions it calls :meth:`is_known`, and unless that is ``True``, collects the
	instances and calls :meth:`add`. The pattern is new if :meth:`add` returns
	``True``. That includes patterns that the search then drops, so that they are not
	built again.
	"""

	def start(self, parent: Parent) -> None:  # noqa: B027
		"""Get ready for the extensions of ``parent``."""

	@abstractmethod
	def is_known(self, extension: Extension) -> bool:
		"""Whether the pattern is known, as far as can be told without its instances.
		A check that can tell now may remember the pattern."""

	def add(self, extension: Extension, instances: InstanceList) -> bool:
		"""Remember a pattern, given all its instances. Whether it was new."""
		return True


class GraphCheck(DuplicateCheck):
	"""A check that looks only at the pattern's graph."""

	def is_known(self, extension: Extension) -> bool:
		return not self.add_graph(extension.graph)

	@abstractmethod
	def add_graph(self, graph: Graph) -> bool:
		"""Remember ``graph``. Whether it was new."""


class CanonicalCheck(GraphCheck):
	"""Compares canonical forms.

	Graphs are also remembered exactly as they were built, so that one built again
	with the same numbering is recognized without another canonical form.
	"""

	def __init__(self) -> None:
		self._built: set[Graph] = set()
		self._forms: set[Graph] = set()

	def add_graph(self, graph: Graph) -> bool:
		if graph in self._built:
			return False
		self._built.add(graph)
		form = canonical_graph(graph)
		if form in self._forms:
			return False
		self._forms.add(form)
		return True


class IsomorphismCheck(GraphCheck):
	"""Tests for an isomorphism with each known pattern that could have one."""

	def __init__(self) -> None:
		self._known: dict[tuple, list[Graph]] = defaultdict(list)

	def add_graph(self, graph: Graph) -> bool:
		alike = self._known[_counts(graph)]
		if any(_same_pattern(graph, other) for other in alike):
			return False
		alike.append(graph)
		return True


class SmallestCheck(DuplicateCheck):
	"""Compares smallest instances. It keeps one instance of each known pattern, but
	has to collect the instances of every duplicate."""

	def __init__(self) -> None:
		self._smallest: set[Key] = set()

	def is_known(self, extension: Extension) -> bool:
		return False

	def add(self, extension: Extension, instances: InstanceList) -> bool:
		# Instance lists are sorted by key.
		key = extension.parent.extender.key(extension.graph, *instances.row(0))
		if key in self._smallest:
			return False
		self._smallest.add(key)
		return True


class LookupCheck(DuplicateCheck):
	"""Looks up one instance of the new pattern. It keeps every instance of every
	known pattern."""

	def __init__(self) -> None:
		self._instances: set[Key] = set()

	def is_known(self, extension: Extension) -> bool:
		return extension.one_key() in self._instances

	def add(self, extension: Extension, instances: InstanceList) -> bool:
		key = KeyMaker(extension.parent.extender, extension.graph)
		self._instances.update(key(*row) for row in instances.rows())
		return True


class BackwardCheck(DuplicateCheck):
	"""Finds the places of the pattern being extended that lead to known patterns.

	A place leads to a known pattern exactly when some step back from any one
	instance of that pattern leaves an instance of the pattern being extended, and
	the step is at that place or an equivalent one. So a duplicate is recognized
	before it is built. The check keeps, for one instance of each known pattern, what
	is left after each step back.
	"""

	def __init__(self) -> None:
		self._rests: dict[Key, list[Step]] = defaultdict(list)
		self._marked: set[Place] = set()

	def start(self, parent: Parent) -> None:
		lookup, rests = parent.lookup, self._rests
		shared = lookup.keys() & rests.keys()
		self._marked = {
			parent.place_of(step, lookup[rest])
			for rest in shared
			for step in rests[rest]
		}

	def is_known(self, extension: Extension) -> bool:
		return not self._marked.isdisjoint(extension.reached)

	def add(self, extension: Extension, instances: InstanceList) -> bool:
		parent = extension.parent
		steps = parent.extender.undo(extension.graph, *instances.row(0))
		for rest, step in steps:
			self._rests[rest].append(step)
			i = parent.lookup.get(rest)
			if i is not None:  # another place of this parent can lead here too
				self._marked.add(parent.place_of(step, i))
		return True


def _counts(g: Graph) -> tuple:
	"""What isomorphic graphs have in common: how many edges there are of each kind,
	size and label, and how many vertices with each label and numbers of edges."""
	edges: Counter = Counter()
	at: list[Counter] = [Counter() for _ in range(g.num_vertices)]
	for e in g.edges:
		ends = edge_ends(e)
		kind = (
			e.part.value,
			tuple(sorted(e.labels)),
			tuple(sorted(r for _, r in ends)),
		)
		edges[kind] += 1
		for v, role in ends:
			at[v][kind, role] += 1
	vertices = Counter(
		(tuple(sorted(labels)), tuple(sorted(counts.items())))
		for labels, counts in zip(g.vertex_labels, at, strict=True)
	)
	return tuple(sorted(edges.items())), tuple(sorted(vertices.items()))


def _same_pattern(g: Graph, h: Graph) -> bool:
	"""Whether two graphs with the same :func:`_counts` are isomorphic, by searching
	for a way to lay ``h`` over ``g``.

	No canonical form is used. With equal numbers of vertices, edges and labels, any
	instance of ``h`` in ``g`` is an isomorphism, so the search may stop at the first
	one, which is what a limit of 0 instances does.
	"""
	if g.minimal_type() != h.minimal_type():
		return False  # one has parallel edges and the other does not
	try:
		_backend.active().find_instances(g, h, 0)
	except CompressionError:
		return True
	return False


CHECKS: dict[str, type[DuplicateCheck]] = {
	"canonical": CanonicalCheck,
	"isomorphism": IsomorphismCheck,
	"smallest": SmallestCheck,
	"lookup": LookupCheck,
	"backward": BackwardCheck,
}
"""The checks by the name the ``duplicates`` option gives them."""

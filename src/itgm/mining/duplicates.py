"""Recognizing a pattern that the search has reached before.

The same pattern can be built in several ways, by taking its steps in different
orders. A :class:`DuplicateCheck` keeps what it needs about the patterns of the
size being built and says whether an extension gives one of them. Every check gives
the same answers; they differ in time and memory.

=================  ==========================================================
``duplicates=``    How it decides
=================  ==========================================================
``"auto"``         picks ``"smallest"`` or ``"backward"`` for each new
                   pattern, whichever should take less time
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

The last three, and so ``"auto"``, use no isomorphism test. Every instance belongs to
exactly one pattern, so two patterns that share an instance are the same. Recognizing a
pattern by a shared instance was published by C. Borgelt and M. Fiedler, "Graph Mining:
Repository vs. Canonical Form" (2007), https://borgelt.net/papers/gfkl_07.pdf. They rely
on complete instance lists, which :mod:`~itgm.mining.extend` keeps.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter, defaultdict

from itgm import _backend
from itgm.codes.canonical import canonical_graph
from itgm.errors import CompressionError
from itgm.graphs.edges import edge_ends
from itgm.graphs.graph import Graph
from itgm.mining.extend import Extension, Key, KeyMaker, Parent, Step
from itgm.mining.places import Place
from itgm.mining.store import InstanceList


class DuplicateCheck(ABC):
	"""The patterns of one size found so far, numbered ``0, 1, 2, ...`` in the order
	they were added.

	For each pattern being extended, the search calls :meth:`start`. For each of its
	extensions it calls :meth:`find`, and if that gives ``None``, collects the
	instances and calls :meth:`add`. That includes patterns that the search then
	drops, so that they are not built again.
	"""

	def __init__(self) -> None:
		self.count = 0
		"""How many patterns are known."""

	def start(self, parent: Parent) -> None:  # noqa: B027
		"""Get ready for the extensions of ``parent``."""

	@abstractmethod
	def find(self, extension: Extension) -> int | None:
		"""The number of the pattern, or ``None`` if it is new as far as can be told
		without its instances. A check that can tell may already remember it."""

	def add(self, extension: Extension, instances: InstanceList) -> int:
		"""The number of a pattern that :meth:`find` did not know, given all its
		instances. If it is new, it gets the next number."""
		self._remember(extension, instances, self.count)
		self.count += 1
		return self.count - 1

	def _remember(  # noqa: B027
		self, extension: Extension, instances: InstanceList, number: int
	) -> None:
		"""Keep what is needed to recognize a new pattern."""


class GraphCheck(DuplicateCheck):
	"""A check that looks only at the pattern's graph."""

	def find(self, extension: Extension) -> int | None:
		return self.find_graph(extension.graph)

	@abstractmethod
	def find_graph(self, graph: Graph) -> int | None:
		"""The number of ``graph``. If it is new, remember it as the next one."""


class CanonicalCheck(GraphCheck):
	"""Compares canonical forms.

	Graphs are also remembered exactly as they were built, so that one built again
	with the same numbering is recognized without another canonical form.
	"""

	def __init__(self) -> None:
		super().__init__()
		self._built: dict[Graph, int] = {}
		self._forms: dict[Graph, int] = {}

	def find_graph(self, graph: Graph) -> int | None:
		known = self._built.get(graph)
		if known is None:
			known = self._forms.setdefault(canonical_graph(graph), self.count)
			self._built[graph] = known
		return None if known == self.count else known


class IsomorphismCheck(GraphCheck):
	"""Tests for an isomorphism with each known pattern that could have one."""

	def __init__(self) -> None:
		super().__init__()
		self._known: dict[tuple, list[tuple[Graph, int]]] = defaultdict(list)

	def find_graph(self, graph: Graph) -> int | None:
		alike = self._known[_counts(graph)]
		for other, number in alike:
			if _same_pattern(graph, other):
				return number
		alike.append((graph, self.count))
		return None


class SmallestCheck(DuplicateCheck):
	"""Compares smallest instances. It keeps one instance of each known pattern, but
	has to collect the instances of every duplicate."""

	def __init__(self) -> None:
		super().__init__()
		self._smallest: dict[Key, int] = {}

	def find(self, extension: Extension) -> int | None:
		return None

	def add(self, extension: Extension, instances: InstanceList) -> int:
		# Instance lists are sorted by key.
		key = extension.parent.extender.key(extension.graph, *instances.row(0))
		number = self._smallest.setdefault(key, self.count)
		self.count += number == self.count
		return number


class LookupCheck(DuplicateCheck):
	"""Looks up one instance of the new pattern. It keeps every instance of every
	known pattern."""

	def __init__(self) -> None:
		super().__init__()
		self._instances: dict[Key, int] = {}

	def find(self, extension: Extension) -> int | None:
		return self._instances.get(extension.one_key())

	def _remember(
		self, extension: Extension, instances: InstanceList, number: int
	) -> None:
		key = KeyMaker(extension.parent.extender, extension.graph)
		self._instances.update((key(*row), number) for row in instances.rows())


class BackwardCheck(DuplicateCheck):
	"""Finds the places of the pattern being extended that lead to known patterns.

	A place leads to a known pattern exactly when some step back from any one
	instance of that pattern leaves an instance of the pattern being extended, and
	the step is at that place or an equivalent one. So a duplicate is recognized
	before it is built. The check keeps, for one instance of each known pattern, what
	is left after each step back.
	"""

	def __init__(self) -> None:
		super().__init__()
		self._rests: dict[Key, list[tuple[Step, int]]] = defaultdict(list)
		self._marked: dict[Place, int] = {}

	def start(self, parent: Parent) -> None:
		lookup, rests = parent.lookup, self._rests
		shared = lookup.keys() & rests.keys()
		self._marked = {
			parent.place_of(step, lookup[rest]): number
			for rest in shared
			for step, number in rests[rest]
		}

	def find(self, extension: Extension) -> int | None:
		shared = self._marked.keys() & extension.reached.keys()
		return self._marked[shared.pop()] if shared else None

	def _remember(
		self, extension: Extension, instances: InstanceList, number: int
	) -> None:
		parent = extension.parent
		steps = parent.extender.undo(extension.graph, *instances.row(0))
		for rest, step in steps:
			self._rests[rest].append((step, number))
			i = parent.lookup.get(rest)
			if i is not None:  # another place of this parent can lead here too
				self._marked[parent.place_of(step, i)] = number


class AutoCheck(SmallestCheck):
	"""Picks a check for each extension.

	Collecting a few instances is the fastest way to recognize a pattern, so an
	extension with fewer than :attr:`many` steps goes to the smallest-instance check.
	One with more is first given to the backward check, which only gets ready for a
	parent, and only remembers a pattern, when such an extension needs it. What it does
	not know may still be a pattern that was found with few steps, so the
	smallest-instance check, which remembers every pattern, always has the last word.
	"""

	many = 5
	"""From how many steps the backward check is asked first. Of 3, 5, 7, 10 and 15,
	none was much better on the graphs of ``benchmarks/bench_mining.py``."""

	def __init__(self) -> None:
		super().__init__()
		self._backward = BackwardCheck()
		self._ready = False

	def start(self, parent: Parent) -> None:
		self._ready = False

	def find(self, extension: Extension) -> int | None:
		if extension.num_found < self.many:
			return None
		if not self._ready:
			self._backward.start(extension.parent)
			self._ready = True
		return self._backward.find(extension)

	def add(self, extension: Extension, instances: InstanceList) -> int:
		number = super().add(extension, instances)
		if extension.num_found >= self.many:
			self._backward._remember(extension, instances, number)
		return number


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
	"auto": AutoCheck,
	"canonical": CanonicalCheck,
	"isomorphism": IsomorphismCheck,
	"smallest": SmallestCheck,
	"lookup": LookupCheck,
	"backward": BackwardCheck,
}
"""The checks by the name the ``duplicates`` option gives them."""

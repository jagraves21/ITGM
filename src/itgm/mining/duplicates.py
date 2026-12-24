"""Recognizing a pattern that the search has reached before.

The same pattern can be built in several ways, by adding its edges in different
orders. A :class:`DuplicateCheck` keeps what it needs about the patterns of the
size being built and says whether a new one is among them. Every check gives the
same answers; they differ in time and memory.

=================  ==========================================================
``duplicates=``    How it decides
=================  ==========================================================
``"canonical"``    compares canonical forms
``"isomorphism"``  tests the new pattern against the known patterns with the
                   same counts, labels and degrees, one at a time
=================  ==========================================================
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter, defaultdict

from itgm import _backend
from itgm.codes.canonical import canonical_graph
from itgm.errors import CompressionError
from itgm.graphs.graph import Graph
from itgm.mining.places import edge_ends


class DuplicateCheck(ABC):
	"""The patterns of one size found so far."""

	@abstractmethod
	def add(self, graph: Graph) -> bool:
		"""Remember ``graph``; whether it was new."""


class CanonicalCheck(DuplicateCheck):
	"""Compares canonical forms.

	Graphs are also remembered exactly as they were built, so that one built again
	with the same numbering is recognized without another canonical form.
	"""

	def __init__(self) -> None:
		self._built: set[Graph] = set()
		self._forms: set[Graph] = set()

	def add(self, graph: Graph) -> bool:
		if graph in self._built:
			return False
		self._built.add(graph)
		form = canonical_graph(graph)
		if form in self._forms:
			return False
		self._forms.add(form)
		return True


class IsomorphismCheck(DuplicateCheck):
	"""Tests for an isomorphism with each known pattern that could have one."""

	def __init__(self) -> None:
		self._known: dict[tuple, list[Graph]] = defaultdict(list)

	def add(self, graph: Graph) -> bool:
		alike = self._known[_counts(graph)]
		if any(_same_pattern(graph, other) for other in alike):
			return False
		alike.append(graph)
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
	"""Whether two graphs with the same :func:`_counts` and no multi-labels are
	isomorphic, by searching for a way to lay ``h`` over ``g``.

	No canonical form is used. With equal numbers of vertices and edges, any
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
}
"""The checks by the name the ``duplicates`` option gives them."""

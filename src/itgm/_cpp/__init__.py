"""C++ backend for itgm: the compiled module ``itgm._core`` behind the backend API.

The functions here have the same names, signatures and results as those in
:mod:`itgm._pure`. They translate itgm's Python objects to the plain values that
``itgm._core`` takes, and back. Importing this package raises ``ImportError``
when the extension was not built.

A :class:`~itgm.graphs.graph.Graph` is translated once, on first use, and the
C++ copy is kept on the graph (graphs are immutable).
"""

from __future__ import annotations

from itgm import _core, _pure
from itgm.codes.bits import BitReader, Bits
from itgm.graphs.edges import UndirectedEdge
from itgm.graphs.graph import Graph

_CACHE = "_core_graph"
_LENGTHS = "_core_lengths"  # set once a length was found in Python


def version() -> str:
	"""Return the version of the backend."""
	return _core.version()


def _graph(g: Graph):
	"""The C++ copy of ``g``, made once and kept on ``g``."""
	cached = g.__dict__.get(_CACHE)
	if cached is None:
		edges = [
			(None, sorted(e.vertices), sorted(e.labels))
			if isinstance(e, UndirectedEdge)
			else (sorted(e.tail), sorted(e.head), sorted(e.labels))
			for e in g.edges
		]
		a = g.alphabets
		cached = _core.Graph(
			g.num_vertices,
			edges,
			[sorted(s) for s in g.vertex_labels],
			(a.vertex, a.undirected, a.directed),
		)
		g.__dict__[_CACHE] = cached
	return cached


def _from_data(data) -> Graph:
	from itgm.graphs.edges import DirectedEdge
	from itgm.graphs.labels import Alphabets

	n, edges, vertex_labels, alphabets = data
	return Graph(
		n,
		[
			UndirectedEdge(head, labels)
			if tail is None
			else DirectedEdge(tail, head, labels)
			for tail, head, labels in edges
		],
		vertex_labels,
		Alphabets(*alphabets),
	)


def _type(t) -> tuple:
	return (
		t.directedness.value,
		t.hyper,
		t.multi,
		t.loops,
		int(t.vertex_labeling),
		int(t.undirected_labeling),
		int(t.directed_labeling),
	)


def _code(code) -> tuple:
	a = code.alphabets
	c = code.config
	return (
		_type(code.graph_type),
		(a.vertex, a.undirected, a.directed),
		(c.count_code.name, c.canonical_form, c.integer_code.name),
	)


# -- canonical forms --------------------------------------------------------------


def canonical_order(g: Graph, form: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
	"""The canonical ``(vertex order, edge order)`` of ``g``."""
	vorder, eorder = _core.canonical_order(_graph(g), form)
	return tuple(vorder), tuple(eorder)


def is_isomorphic(g: Graph, h: Graph) -> bool:
	"""Whether ``g`` and ``h`` are isomorphic, labels included."""
	return _core.is_isomorphic(_graph(g), _graph(h))


# -- graph codes ------------------------------------------------------------------


def code_parts(code, g: Graph) -> list[tuple[str, Bits]]:
	"""The named pieces of ``g``'s codeword under ``code`` (``g`` already checked)."""
	return [
		(name, Bits(bits)) for name, bits in _core.code_parts(_graph(g), *_code(code))
	]


def code_decode_from(code, reader: BitReader) -> Graph:
	"""Read one codeword of ``code`` from ``reader`` and return its graph."""
	data, end = _core.code_decode_from(reader._s, reader._pos, *_code(code))
	reader._pos = end
	return _from_data(data)


def code_length(code, g: Graph, theoretical: bool) -> int | float:
	"""The codeword length of ``g`` under ``code``, after checking ``g``.

	A length costs less than making the graph's C++ copy, so the first length of
	a graph without one is found in Python; from the second on, the copy is made
	and kept, and lengths take microseconds.
	"""
	if not isinstance(g, Graph) or (
		_CACHE not in g.__dict__ and not g.__dict__.get(_LENGTHS)
	):
		if isinstance(g, Graph):
			g.__dict__[_LENGTHS] = True
		return _pure.code_length(code, g, theoretical)
	return _core.code_length(_graph(g), *_code(code), theoretical)


# -- subsets ----------------------------------------------------------------------


def rank_subset(items: list[int], n: int) -> int:
	"""The lexicographic rank of a sorted, checked subset of ``0 .. n-1``."""
	bits = _core.rank_subset(items, n)
	return int(bits, 2) if bits else 0


def unrank_subset(rank: int, n: int, k: int) -> tuple[int, ...]:
	"""The ``k``-subset with the given (checked) rank, sorted."""
	return tuple(_core.unrank_subset(format(rank, "b") if rank else "", n, k))

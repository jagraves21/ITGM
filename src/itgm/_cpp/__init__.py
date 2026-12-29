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
from itgm.graphs.graph_type import GraphType

_CACHE = "_core_graph"
_LENGTHS = "_core_lengths"  # set once a length was found in Python
_MAX_INT = 2**31 - 1  # the largest vertex or edge number that C++ holds
_MAX_LIMIT = 2**64 - 1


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


def _is_first_length(g) -> bool:
	"""Whether ``g`` is a graph without a C++ copy and no length of it was found
	yet. Asking counts as finding one."""
	if not isinstance(g, Graph) or _CACHE in g.__dict__ or _LENGTHS in g.__dict__:
		return False
	g.__dict__[_LENGTHS] = True
	return True


def _from_data(data, core=None) -> Graph:
	"""The graph of plain ``data``, which keeps its C++ copy ``core`` if given."""
	from itgm.graphs.edges import DirectedEdge
	from itgm.graphs.labels import Alphabets

	n, edges, vertex_labels, alphabets = data
	g = Graph(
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
	if core is not None:
		g.__dict__[_CACHE] = core
	return g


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


def _config(c) -> tuple:
	return (c.count_code.name, c.canonical_form, c.integer_code.name)


def _code(code) -> tuple:
	a = code.alphabets
	return (
		_type(code.graph_type),
		(a.vertex, a.undirected, a.directed),
		_config(code.config),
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
	if not isinstance(g, Graph) or _is_first_length(g):
		return _pure.code_length(code, g, theoretical)
	return _core.code_length(_graph(g), *_code(code), theoretical)


# -- compression ------------------------------------------------------------------


def _instances(items: tuple) -> list[tuple] | None:
	"""``Instance`` objects as plain tuples, or ``None`` if one cannot be one in
	C++."""
	from itgm.compression.instances import Instance

	out = []
	for x in items:
		if not isinstance(x, Instance):
			return None
		if max(x.vertices, default=0) > _MAX_INT or max(x.edges, default=0) > _MAX_INT:
			return None
		out.append((x.vertices, x.edges))
	return out


def _compression(
	data, pattern, instances, mode, graph_type, config, theoretical, check
) -> tuple | None:
	"""The arguments of ``itgm._core``'s compression functions, or ``None`` if one is
	of the wrong kind. The pure backend then raises the error."""
	from itgm.compression.scheme import Mode

	if not (isinstance(data, Graph) and isinstance(pattern, Graph)):
		return None
	if graph_type is not None and not isinstance(graph_type, GraphType):
		return None
	try:
		mode = Mode(mode)
	except ValueError:
		return None
	plain = _instances(instances)
	if plain is None:
		return None
	return (
		_graph(data),
		_graph(pattern),
		plain,
		mode.value,
		None if graph_type is None else _type(graph_type),
		_config(config),
		bool(theoretical),
		bool(check),
	)


def find_instances(data: Graph, pattern: Graph, limit: int | None) -> list:
	"""Every instance of ``pattern`` (already checked) in ``data``, sorted."""
	from itgm.compression.instances import Instance

	if limit is not None:
		limit = min(limit, _MAX_LIMIT)
	found = _core.find_instances(_graph(data), _graph(pattern), limit)
	return [Instance._of(vertices, edges) for vertices, edges in found]


def compressed_length(
	data,
	pattern,
	instances: tuple,
	mode,
	graph_type,
	config,
	theoretical: bool,
	check: bool,
) -> int | float:
	"""L(D | H), after checking the arguments.

	As in :func:`code_length`, the first length of a graph without a C++ copy is
	found in Python.
	"""
	args = (data, pattern, instances, mode, graph_type, config, theoretical, check)
	plain = None if _is_first_length(data) else _compression(*args)
	if plain is None:
		return _pure.compressed_length(*args)
	return _core.compressed_length(*plain)


def select_instances(
	data,
	pattern,
	instances: tuple,
	mode,
	graph_type,
	config,
	theoretical: bool,
	check: bool,
	method,
	objective,
	limit: int,
):
	"""The ``Selection`` of disjoint ``instances``, after checking the arguments
	before ``method``."""
	from itgm.compression.instances import Instance
	from itgm.compression.select import Method, Selection

	args = (data, pattern, instances, mode, graph_type, config, theoretical, check)
	plain = _compression(*args)
	if plain is None:
		return _pure.select_instances(*args, method, objective, limit)
	chosen, length, used, optimal = _core.select_instances(
		*plain, method.value, objective.value, min(limit, _MAX_LIMIT)
	)
	return Selection(
		tuple(Instance._of(vertices, edges) for vertices, edges in chosen),
		length,
		Method(used),
		optimal,
	)


# -- mining -----------------------------------------------------------------------


def memory_store(keep: str):
	"""A store that keeps instance lists in memory, for :func:`search`."""
	from itgm._cpp.mining import MemoryStore

	return MemoryStore(keep)


def search(data, settings, hooks, store, start=None, initial=()):
	"""A search of a dataset, or of its ``Joined`` form, which goes on from ``start`` if
	given. It begins with the ``initial`` patterns if there are any."""
	from itgm._cpp.mining import OrderedSearch, Search
	from itgm.mining.settings import ONE_AT_A_TIME

	if settings.search in ONE_AT_A_TIME:
		return OrderedSearch(data, settings, hooks, store, start, initial)
	return Search(data, settings, hooks, store, start, initial)


# -- subsets ----------------------------------------------------------------------


def rank_subset(items: list[int], n: int) -> int:
	"""The lexicographic rank of a sorted, checked subset of ``0 .. n-1``."""
	bits = _core.rank_subset(items, n)
	return int(bits, 2) if bits else 0


def unrank_subset(rank: int, n: int, k: int) -> tuple[int, ...]:
	"""The ``k``-subset with the given (checked) rank, sorted."""
	return tuple(_core.unrank_subset(format(rank, "b") if rank else "", n, k))

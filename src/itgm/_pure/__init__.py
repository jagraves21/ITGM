"""Pure-Python backend for itgm.

Every function here has a C++ counterpart with the same name, signature and
result in :mod:`itgm._cpp`, which calls the compiled ``itgm._core``. The public
API (:mod:`itgm.codes` and the rest) calls the active backend's functions,
:func:`itgm._backend.active`; arguments are checked before they get here.
"""

from __future__ import annotations

from itgm._version import __version__


def version() -> str:
	"""Return the version of the backend."""
	return __version__


# -- canonical forms --------------------------------------------------------------


def canonical_order(g, form: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
	"""The canonical ``(vertex order, edge order)`` of ``g``."""
	from itgm.codes import canonical

	return canonical._canonical_order(g, form)


def is_isomorphic(g, h) -> bool:
	"""Whether ``g`` and ``h`` are isomorphic, labels included."""
	from itgm.codes import canonical

	return canonical._refined(g)[0] == canonical._refined(h)[0]


# -- graph codes ------------------------------------------------------------------


def code_parts(code, g) -> list:
	"""The named pieces of ``g``'s codeword under ``code`` (``g`` already checked)."""
	return code._parts(g)


def code_decode_from(code, reader):
	"""Read one codeword of ``code`` from ``reader`` and return its graph."""
	return code._decode_from(reader)


def code_length(code, g, theoretical: bool) -> int | float:
	"""The codeword length of ``g`` under ``code``, after checking ``g``."""
	from itgm.codes.components import GraphStats

	code.check(g)
	return code.length_of(GraphStats.of(g), theoretical)


# -- compression ------------------------------------------------------------------


def find_instances(data, pattern, limit: int | None) -> list:
	"""Every instance of ``pattern`` (already checked) in ``data``, sorted."""
	from itgm.compression import find

	return find._find_instances(data, pattern, limit)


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
	"""L(D | H), after checking the arguments."""
	from itgm.compression import length

	return length._compressed_length(
		data, pattern, instances, mode, graph_type, config, theoretical, check
	)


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
	from itgm.compression import select

	return select._select_instances(
		data,
		pattern,
		instances,
		mode,
		graph_type,
		config,
		theoretical,
		check,
		method,
		objective,
		limit,
	)


# -- mining -----------------------------------------------------------------------


def memory_store(keep: str):
	"""A store that keeps instance lists in memory, for :func:`search`."""
	from itgm.mining.store import MemoryStore

	return MemoryStore(keep)


def search(data, settings, hooks, store, start=None, initial=()):
	"""A search of a dataset, or of its ``Joined`` form, which goes on from ``start`` if
	given. It begins with the ``initial`` patterns if there are any."""
	from itgm.mining.bound import BoundedSearch
	from itgm.mining.ordered import OrderedSearch
	from itgm.mining.search import Search
	from itgm.mining.settings import BRANCH_AND_BOUND, ONE_AT_A_TIME

	if settings.search in ONE_AT_A_TIME:
		return OrderedSearch(data, settings, hooks, store, start, initial)
	if settings.search == BRANCH_AND_BOUND:
		return BoundedSearch(data, settings, hooks, store, start, initial)
	return Search(data, settings, hooks, store, start, initial)


# -- subsets ----------------------------------------------------------------------


def rank_subset(items: list[int], n: int) -> int:
	"""The lexicographic rank of a sorted, checked subset of ``0 .. n-1``."""
	from itgm.codes import subsets

	return subsets._rank_subset(items, n)


def unrank_subset(rank: int, n: int, k: int) -> tuple[int, ...]:
	"""The ``k``-subset with the given (checked) rank, sorted."""
	from itgm.codes import subsets

	return subsets._unrank_subset(rank, n, k)

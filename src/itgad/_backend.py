"""The searches of itgad in the backend that :mod:`itgm` uses.

They run in C++ (``itgad._core``) when itgm's C++ backend is active and the extension
was built, and otherwise in Python, with the same results.
"""

from __future__ import annotations

from typing import NamedTuple

from itgad.extra import ExtraEdge, extra_edges
from itgad.near import NearMatch, near_matches
from itgm import _backend
from itgm.compression.find import _find_instances
from itgm.graphs.graph import Graph

_MAX_INT = 2**31 - 1
_MAX_LIMIT = 2**64 - 1


class Found(NamedTuple):
	"""What :func:`search` finds."""

	num_instances: int
	"""How many sets of vertices have an exact instance of the norm."""
	covered: list[int]
	"""The data vertices that are in one, sorted."""
	matches: list[NearMatch]
	extras: list[ExtraEdge]


def core():
	"""``itgad._core``, or ``None`` to search in Python."""
	if not _backend.active().__name__.endswith("_cpp"):
		return None
	try:
		from itgad import _core
	except ImportError:
		if _backend._env_flag("ITGM_REQUIRE_CPP"):
			raise
		return None
	return _core


def search_in_python(
	data: Graph,
	norm: Graph,
	max_changes: int,
	extra: bool,
	overlap: bool,
	limit: int | None,
) -> Found:
	"""See :func:`search`."""
	found = _find_instances(data, norm, limit)
	matches: list[NearMatch] = []
	if max_changes:
		matches = near_matches(data, norm, found, max_changes, overlap, limit)
	return Found(
		len({frozenset(x.vertices) for x in found}),
		sorted({v for x in found for v in x.vertices}),
		matches,
		extra_edges(data, norm, found, overlap) if extra else [],
	)


def search(
	data: Graph,
	norm: Graph,
	max_changes: int,
	extra: bool,
	overlap: bool,
	limit: int | None,
) -> Found:
	"""The near matches of a norm that was already checked, unless ``max_changes`` is 0,
	and the extra edges at its instances, if ``extra``."""
	c = core()
	if c is None:
		return search_in_python(data, norm, max_changes, extra, overlap, limit)
	from itgm._cpp import _graph

	instances, covered, matches, extras = c.search(
		_graph(data),
		_graph(norm),
		min(max_changes, _MAX_INT),
		extra,
		overlap,
		None if limit is None else min(limit, _MAX_LIMIT),
	)
	return Found(
		instances,
		covered,
		[NearMatch(tuple(f), tuple(g), group) for f, g, group in matches],
		[ExtraEdge(tuple(f), tuple(g), e, n) for f, g, e, n in extras],
	)

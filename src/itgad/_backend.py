"""The search for near matches in the backend that :mod:`itgm` uses.

It runs in C++ (``itgad._core``) when itgm's C++ backend is active and the extension was
built, and otherwise in Python, with the same results.
"""

from __future__ import annotations

from itgad import near
from itgm import _backend
from itgm.graphs.graph import Graph

_MAX_INT = 2**31 - 1
_MAX_LIMIT = 2**64 - 1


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


def near_matches(
	data: Graph, norm: Graph, max_changes: int, overlap: bool, limit: int | None
) -> near.NearMatches:
	"""See :func:`itgad.near.near_matches`."""
	c = core()
	if c is None:
		return near.near_matches(data, norm, max_changes, overlap, limit)
	from itgm._cpp import _graph

	instances, covered, matches = c.near_matches(
		_graph(data),
		_graph(norm),
		min(max_changes, _MAX_INT),
		overlap,
		None if limit is None else min(limit, _MAX_LIMIT),
	)
	return near.NearMatches(
		instances,
		covered,
		[near.NearMatch(tuple(f), tuple(g), group) for f, g, group in matches],
	)

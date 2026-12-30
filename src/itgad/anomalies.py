"""Finding anomalies: the near matches of the norm and the extra parts at its instances,
the rarest and closest first."""

from __future__ import annotations

import enum
from bisect import bisect_right
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace

from itgad import _backend
from itgad.changes import Change, ChangeKind, Costs, changes_of
from itgad.code import ChangeCode, ExtraCode
from itgad.errors import AnomalyError
from itgad.extra import ExtraEdge, attachment_of
from itgad.near import NearMatch, is_connected
from itgm.compression.collection import check_labels
from itgm.compression.instances import check_pattern
from itgm.graphs.dataset import Dataset
from itgm.graphs.graph import Graph
from itgm.mining.joined import Joined
from itgm.mining.result import MinedPattern

NEAR_LIMIT = 1_000_000
"""The default ``limit`` of :func:`find_anomalies`, in near matches."""

KINDS = ("changed", "missing", "extra")
"""The kinds of anomalies: GBAD's modifications, deletions and insertions."""


class Score(enum.Enum):
	"""What the frequency of an anomaly is multiplied by."""

	COST = "cost"
	"""The cost of its changes, as in GBAD."""
	BITS = "bits"
	"""The bits it takes to describe them, an addition of ITGAD."""


@dataclass(frozen=True, slots=True)
class Anomaly:
	"""A place in the data that almost matches the norm, or an extra edge at one that
	does."""

	vertices: tuple[int | None, ...]
	"""The data vertex for each vertex of the norm, ``None`` for a missing one."""
	edges: tuple[int | None, ...]
	"""The index of the data edge for each edge of the norm, or ``None``."""
	changes: tuple[Change, ...]
	"""How it differs from the norm."""
	frequency: int
	"""How many of the places found look like this one, itself included. For an extra
	edge, how many of the extra edges do."""
	cost: float
	"""What the changes cost."""
	bits: float
	"""How many bits it takes to describe them."""
	score: float
	"""The lowest is the most anomalous. It is the frequency times the cost or the bits,
	or for an extra edge and its cost, the :attr:`share` times the average cost of its
	changes."""
	extra_edge: int | None = None
	"""The extra data edge, if there is one. Then :attr:`vertices` and :attr:`edges` are
	the instance that it is attached to."""
	share: float | None = None
	"""For an extra edge, the frequency divided by the number of extra edges."""
	graph: int = 0
	"""Which graph of a collection it is in. The vertices and edges have that graph's
	own numbers."""

	@property
	def kind(self) -> str:
		"""``"changed"`` if only labels differ, ``"missing"`` if parts are only missing,
		``"mixed"`` if both, and ``"extra"`` for an extra edge."""
		if self.extra_edge is not None:
			return "extra"
		gone = (ChangeKind.MISSING_VERTEX, ChangeKind.MISSING_EDGE)
		missing = [c.kind in gone for c in self.changes]
		return "missing" if all(missing) else "mixed" if any(missing) else "changed"


@dataclass(frozen=True)
class Findings:
	"""What :func:`find_anomalies` finds."""

	norm: Graph
	num_instances: int
	"""How many sets of vertices have an exact instance of the norm."""
	num_covered: int
	"""How many data vertices are in one. If it is few, the norm says little about what
	is normal in the data."""
	num_graphs: int
	"""How many graphs of a collection have an instance."""
	anomalies: tuple[Anomaly, ...]
	"""The changed and missing parts, the most anomalous first."""
	extras: tuple[Anomaly, ...]
	"""The extra edges, the most anomalous first. They are a list of their own because a
	share cannot be compared with a cost."""

	def by_bits(self) -> list[Anomaly]:
		"""All anomalies in one list, by their bits times their frequency, whichever
		score they were found with."""
		return sorted(
			[*self.anomalies, *self.extras],
			key=lambda a: (a.frequency * a.bits, len(a.changes)),
		)


def _check(data, norm, max_changes, costs, limit) -> tuple[Joined, Graph]:
	"""The data as one graph, and the norm, once everything is known to be valid."""
	if isinstance(data, Graph):
		data = Dataset(data)
	if not isinstance(data, Dataset):
		raise AnomalyError(f"the data must be a Graph or a Dataset, got {data!r}")
	if isinstance(norm, MinedPattern):
		norm = norm.graph
	if not isinstance(norm, Graph):
		raise AnomalyError(f"the norm must be a Graph or a MinedPattern, got {norm!r}")
	check_labels(data)
	joined = Joined(data)
	check_pattern(norm, joined.graph, joined.graph.minimal_type())
	if not norm.num_edges():
		raise AnomalyError("the norm must have an edge")
	if not is_connected(norm.num_vertices, [e.all_vertices() for e in norm.edges]):
		raise AnomalyError("the norm must be connected")

	def whole(value: object, least: int) -> bool:
		is_int = isinstance(value, int) and not isinstance(value, bool)
		return is_int and value >= least

	if not whole(max_changes, 1):
		raise AnomalyError(f"max_changes must be an int >= 1, got {max_changes!r}")
	if limit is not None and not whole(limit, 0):
		raise AnomalyError(f"limit must be an int >= 0 or None, got {limit!r}")
	if not isinstance(costs, Costs):
		raise AnomalyError(f"costs must be a Costs, got {costs!r}")
	return joined, norm


def _kinds(kinds: Iterable[str]) -> set[str]:
	out = {kinds} if isinstance(kinds, str) else set(kinds)
	for kind in out:
		if kind not in KINDS:
			raise AnomalyError(f"a kind is one of {', '.join(KINDS)}, got {kind!r}")
	return out


def _near(
	data: Graph,
	norm: Graph,
	matches: list[NearMatch],
	costs: Costs,
	by_cost: bool,
	theoretical: bool,
) -> list[Anomaly]:
	"""The near matches with their scores."""
	t = data.minimal_type()
	code = ChangeCode(norm, t, data.alphabets)
	frequencies = Counter(m.group for m in matches)
	known: dict[tuple[Change, ...], tuple[float, float]] = {}
	out = []
	for m in matches:
		changes = changes_of(data, norm, t, m.vertices, m.edges)
		if changes not in known:
			known[changes] = costs.of(changes), code.length(changes, theoretical)
		cost, bits = known[changes]
		frequency = frequencies[m.group]
		out.append(
			Anomaly(
				tuple([None if v < 0 else v for v in m.vertices]),
				tuple([None if e < 0 else e for e in m.edges]),
				changes,
				frequency,
				cost,
				bits,
				frequency * (cost if by_cost else bits),
			)
		)
	return out


def _extras(
	data: Graph,
	norm: Graph,
	extras: list[ExtraEdge],
	costs: Costs,
	by_cost: bool,
	theoretical: bool,
) -> list[Anomaly]:
	"""The extra edges with their scores."""
	code = ExtraCode(norm, data.minimal_type(), data.alphabets)
	out = []
	for x in extras:
		new = sorted(data.edges[x.extra].all_vertices() - set(x.vertices))
		changes = (
			*[Change(ChangeKind.EXTRA_VERTEX, v) for v in new],
			Change(ChangeKind.EXTRA_EDGE, x.extra),
		)
		cost = costs.of(changes)
		bits = code.length(attachment_of(data, x.vertices, x.extra), theoretical)
		share = x.frequency / len(extras)
		if by_cost:
			score = share * (cost / len(changes))
		else:
			score = x.frequency * bits
		out.append(
			Anomaly(
				x.vertices,
				x.edges,
				changes,
				x.frequency,
				cost,
				bits,
				score,
				x.extra,
				share,
			)
		)
	return out


def _graph_of(joined: Joined, vertex: int) -> int:
	return bisect_right(joined.vertex_starts, vertex) - 1


def _in_its_graph(a: Anomaly, joined: Joined) -> Anomaly:
	"""An anomaly in the joined graph, with the numbers of the graph that it is in."""
	i = _graph_of(joined, next(v for v in a.vertices if v is not None))
	v, e = joined.vertex_starts[i], joined.edge_starts[i]

	def moved(c: Change) -> Change:
		if c.kind is ChangeKind.EXTRA_VERTEX:
			return replace(c, where=c.where - v)
		if c.kind is ChangeKind.EXTRA_EDGE:
			return replace(c, where=c.where - e)
		return c

	return replace(
		a,
		graph=i,
		vertices=tuple([None if x is None else x - v for x in a.vertices]),
		edges=tuple([None if x is None else x - e for x in a.edges]),
		changes=tuple(map(moved, a.changes)),
		extra_edge=None if a.extra_edge is None else a.extra_edge - e,
	)


def find_anomalies(
	data: Graph | Dataset,
	norm: Graph | MinedPattern,
	*,
	max_changes: int = 1,
	costs: Costs | None = None,
	score: Score | str = Score.COST,
	overlap: bool = False,
	theoretical: bool = False,
	limit: int | None = NEAR_LIMIT,
	kinds: Iterable[str] = KINDS,
) -> Findings:
	"""The places in ``data`` that differ from the ``norm`` a little, the most anomalous
	first.

	The norm is a pattern that :func:`itgm.mining.mine` found, or any connected graph
	with an edge. A place may differ in at most ``max_changes`` ways: an edge that is
	missing, or a label that is another one. A vertex that has lost its last edge is
	missing too, which does not count for the maximum, but does for the cost. An extra
	part is always one edge, with the new vertices that it brings.

	The data can be a collection of graphs. Then the frequencies count all graphs
	together, and each anomaly says which :attr:`~Anomaly.graph` it is in.

	The score is the cost of the changes times the frequency, as in GBAD. For an extra
	part it is its share of the extra parts, as in GBAD, times the average cost of its
	changes. ``costs`` sets what each kind of change costs, 1 by default. It changes the
	scores, but not which places are found. With ``score="bits"``, the length of the
	changes in bits (see :mod:`itgad.code`) times the frequency is the score of every
	kind; with ``theoretical``, that length is not rounded up to whole bits.

	A place that shares a vertex with an exact instance of the norm is left out unless
	``overlap``, because it is usually a part of the instance and a random neighbor. In
	the same way, an edge that is in an instance is not extra to another one unless
	``overlap``.

	``kinds`` are those to look for: ``"changed"``, ``"missing"`` and ``"extra"``, all
	by default. Places that are both changed and missing need both.

	Raises :class:`~itgad.errors.AnomalyError` if an argument is not valid or if there
	are more than ``limit`` near matches (``None`` for no limit), and
	:class:`~itgm.errors.CompressionError` if the norm does not fit the data or has more
	than ``limit`` instances.
	"""
	costs = Costs() if costs is None else costs
	joined, norm = _check(data, norm, max_changes, costs, limit)
	data = joined.graph
	try:
		score = Score(score)
	except ValueError:
		raise AnomalyError(f"score must be 'cost' or 'bits', got {score!r}") from None
	kinds = _kinds(kinds)
	near = "changed" in kinds or "missing" in kinds
	found = _backend.search(
		data, norm, max_changes if near else 0, "extra" in kinds, bool(overlap), limit
	)
	by_cost = score is Score.COST
	anomalies = _near(data, norm, found.matches, costs, by_cost, theoretical)
	if near and not {"changed", "missing"} <= kinds:
		anomalies = [a for a in anomalies if a.kind in kinds]
	extras = _extras(data, norm, found.extras, costs, by_cost, theoretical)
	# They come sorted by vertices and edges, which settles ties.
	for each in (anomalies, extras):
		each.sort(key=lambda a: (a.score, len(a.changes)))
	if len(joined) > 1:
		anomalies = [_in_its_graph(a, joined) for a in anomalies]
		extras = [_in_its_graph(a, joined) for a in extras]
	return Findings(
		norm,
		found.num_instances,
		len(found.covered),
		len({_graph_of(joined, v) for v in found.covered}),
		tuple(anomalies),
		tuple(extras),
	)

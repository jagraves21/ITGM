"""Finding anomalies: the near matches of the norm, the rarest and closest first."""

from __future__ import annotations

import enum
from collections import Counter
from dataclasses import dataclass

from itgad import _backend
from itgad.changes import Change, ChangeKind, Costs, changes_of
from itgad.code import ChangeCode
from itgad.errors import AnomalyError
from itgad.near import is_connected
from itgm.compression.instances import check_pattern
from itgm.graphs.dataset import Dataset
from itgm.graphs.graph import Graph
from itgm.mining.result import MinedPattern

NEAR_LIMIT = 1_000_000
"""The default ``limit`` of :func:`find_anomalies`, in near matches."""


class Score(enum.Enum):
	"""What the frequency of an anomaly is multiplied by."""

	COST = "cost"
	"""The cost of its changes, as in GBAD."""
	BITS = "bits"
	"""The bits it takes to describe them, an addition of ITGAD."""


@dataclass(frozen=True, slots=True)
class Anomaly:
	"""A place in the data that almost matches the norm."""

	vertices: tuple[int | None, ...]
	"""The data vertex for each vertex of the norm, ``None`` for a missing one."""
	edges: tuple[int | None, ...]
	"""The index of the data edge for each edge of the norm, or ``None``."""
	changes: tuple[Change, ...]
	"""How it differs from the norm."""
	frequency: int
	"""How many of the places found look like this one, itself included."""
	cost: float
	"""What the changes cost."""
	bits: float
	"""How many bits it takes to describe them."""
	score: float
	"""The frequency times the cost or the bits. The lowest is the most anomalous."""

	@property
	def kind(self) -> str:
		"""``"changed"`` if only labels differ, ``"missing"`` if parts are only missing,
		and ``"mixed"`` if both."""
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
	anomalies: tuple[Anomaly, ...]
	"""The most anomalous first."""


def _check(data, norm, max_changes, costs, limit) -> tuple[Graph, Graph]:
	"""The data and the norm as graphs, once everything is known to be valid."""
	if isinstance(data, Dataset):
		if len(data) != 1:
			raise AnomalyError(f"the data must be one graph, got {len(data)}")
		data = data[0]
	if not isinstance(data, Graph):
		raise AnomalyError(f"the data must be a Graph or a Dataset, got {data!r}")
	if isinstance(norm, MinedPattern):
		norm = norm.graph
	if not isinstance(norm, Graph):
		raise AnomalyError(f"the norm must be a Graph or a MinedPattern, got {norm!r}")
	check_pattern(norm, data, data.minimal_type())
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
	return data, norm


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
) -> Findings:
	"""The places in ``data`` that differ from the ``norm`` a little, the most anomalous
	first.

	The norm is a pattern that :func:`itgm.mining.mine` found, or any connected graph
	with an edge. A place may differ in at most ``max_changes`` ways: an edge that is
	missing, or a label that is another one. A vertex that has lost its last edge is
	missing too, which does not count for the maximum, but does for the cost.

	The score is the cost of the changes times the frequency, as in GBAD. ``costs`` sets
	what each kind of change costs, 1 by default. It changes the scores, but not which
	places are found. With ``score="bits"``, the length of the changes in bits (see
	:class:`~itgad.code.ChangeCode`) takes the place of the cost; with ``theoretical``,
	that length is not rounded up to whole bits.

	A place that shares a vertex with an exact instance of the norm is left out unless
	``overlap``, because it is usually a part of the instance and a random neighbor.

	Raises :class:`~itgad.errors.AnomalyError` if an argument is not valid or if there
	are more than ``limit`` near matches (``None`` for no limit), and
	:class:`~itgm.errors.CompressionError` if the norm does not fit the data or has more
	than ``limit`` instances.
	"""
	costs = Costs() if costs is None else costs
	data, norm = _check(data, norm, max_changes, costs, limit)
	try:
		score = Score(score)
	except ValueError:
		raise AnomalyError(f"score must be 'cost' or 'bits', got {score!r}") from None
	found = _backend.near_matches(data, norm, max_changes, bool(overlap), limit)
	t = data.minimal_type()
	code = ChangeCode(norm, t, data.alphabets)
	frequencies = Counter(m.group for m in found.matches)
	known: dict[tuple[Change, ...], tuple[float, float]] = {}
	anomalies = []
	for m in found.matches:
		changes = changes_of(data, norm, t, m.vertices, m.edges)
		if changes not in known:
			known[changes] = costs.of(changes), code.length(changes, theoretical)
		cost, bits = known[changes]
		frequency = frequencies[m.group]
		anomalies.append(
			Anomaly(
				tuple([None if v < 0 else v for v in m.vertices]),
				tuple([None if e < 0 else e for e in m.edges]),
				changes,
				frequency,
				cost,
				bits,
				frequency * (cost if score is Score.COST else bits),
			)
		)
	# The near matches come sorted by vertices and edges, which settles ties.
	anomalies.sort(key=lambda a: (a.score, len(a.changes)))
	return Findings(norm, found.num_instances, found.num_covered, tuple(anomalies))

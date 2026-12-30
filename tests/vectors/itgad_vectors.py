"""The shared test vectors of itgad (``itgad/anomalies.json``), for ``make_vectors``.

Graphs are written as ``.itgm`` text, an anomaly's place as ``"vertices : edges"`` with
``-`` for a missing one and ``" + edge"`` after it for an extra edge, and a change as
``"kind where label found"``.
"""

from __future__ import annotations

import random

from itgad import (
	Anomaly,
	AnomalyError,
	ChangeCode,
	Costs,
	ExtraCode,
	find_anomalies,
)
from itgad.extra import attachment_of
from itgad.near import is_connected
from itgm import DirectedEdge, Graph, UndirectedEdge
from tests.vectors.compression_vectors import random_case, text
from tests.vectors.forms import real

COSTS = Costs(
	vertex_label=0.5,
	edge_label=2,
	missing_vertex=3,
	missing_edge=1.25,
	extra_vertex=0.75,
	extra_edge=4,
)


def place(a: Anomaly) -> str:
	def numbers(values) -> str:
		return " ".join("-" if v is None else str(v) for v in values)

	out = numbers(a.vertices) + " : " + numbers(a.edges)
	return out if a.extra_edge is None else f"{out} + {a.extra_edge}"


def scores(found) -> list[list]:
	return [[place(a), real(a.score)] for a in found]


def altered(rng: random.Random, data: Graph) -> Graph:
	"""The graph with a few edges gone and a few labels changed."""

	def labels(old, size: int):
		if not old or rng.random() < 0.85:
			return old
		return (old - {rng.choice(sorted(old))}) | {rng.randrange(size)}

	a = data.alphabets
	edges = []
	for e in data.edges:
		if rng.random() < 0.1:
			continue
		new = labels(e.labels, a.size(e.part))
		edges.append(
			UndirectedEdge(e.vertices, new)
			if isinstance(e, UndirectedEdge)
			else DirectedEdge(e.tail, e.head, new)
		)
	vertex_labels = [labels(s, a.vertex) for s in data.vertex_labels]
	return Graph(data.num_vertices, edges, vertex_labels, a)


def random_anomaly_case(rng: random.Random) -> tuple[Graph, Graph]:
	"""A data graph with altered copies of a connected norm, and the norm."""
	while True:
		data, norm, _ = random_case(rng, 4)
		edges = [e.all_vertices() for e in norm.edges]
		if not edges or not is_connected(norm.num_vertices, edges):
			continue
		data = altered(rng, data)
		try:
			find_anomalies(data, norm)
		except ValueError:  # the data is of another type now
			continue
		return data, norm


def anomalies() -> dict:
	rng = random.Random(20)
	cases = []
	for i in range(150):
		data, norm = random_anomaly_case(rng)
		options = {"max_changes": 1 + i % 3, "overlap": i % 2 == 1}
		found = find_anomalies(data, norm, **options)
		weighed = find_anomalies(data, norm, costs=COSTS, **options)
		bits = find_anomalies(data, norm, score="bits", theoretical=True, **options)
		code = ChangeCode(norm, data.minimal_type(), data.alphabets)
		extra_code = ExtraCode(norm, data.minimal_type(), data.alphabets)
		rows = []
		for a in (*found.anomalies, *found.extras):
			changes = [
				" ".join(
					str(x)
					for x in (c.kind.value, c.where, c.label, c.found)
					if x is not None
				)
				for c in a.changes
			]
			if a.extra_edge is None:
				word = code.encode(a.changes)
			else:
				word = extra_code.encode(attachment_of(data, a.vertices, a.extra_edge))
			rows.append(
				{
					"place": place(a),
					"kind": a.kind,
					"changes": changes,
					"frequency": a.frequency,
					"code": str(word),
				}
			)
		error = None
		if found.anomalies:
			try:
				find_anomalies(data, norm, limit=0, **options)
			except ValueError as exc:
				error = str(exc) if isinstance(exc, AnomalyError) else None
		cases.append(
			{
				"data": text(data),
				"norm": text(norm),
				**options,
				"num_instances": found.num_instances,
				"num_covered": found.num_covered,
				"num_extras": len(found.extras),
				"anomalies": rows,
				"weighed": scores([*weighed.anomalies, *weighed.extras]),
				"by_bits": scores(bits.by_bits()),
				"limit_error": error,
			}
		)
	return {"cases": cases}

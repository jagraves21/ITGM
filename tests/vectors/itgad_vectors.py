"""The shared test vectors of itgad (``itgad/anomalies.json`` and ``itgad/cli.json``),
for ``make_vectors``.

Graphs are written as ``.itgm`` text, an anomaly's place as ``"vertices : edges"`` with
``-`` for a missing one and ``" + edge"`` after it for an extra edge, and a change as
``"kind where label found"``.
"""

from __future__ import annotations

import os
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from itgad import (
	Anomaly,
	AnomalyError,
	ChangeCode,
	Costs,
	ExtraCode,
	find_anomalies,
)
from itgad.cli import main
from itgad.extra import attachment_of
from itgad.near import is_connected
from itgm import Dataset, DirectedEdge, Graph, UndirectedEdge
from itgm.io.native import format_dataset
from tests.itgm.cli.run import DOC_EXAMPLES, run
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


def random_collection(rng: random.Random) -> tuple[Dataset, Graph]:
	"""The same with two to four altered copies of a data graph."""
	while True:
		data, norm = random_anomaly_case(rng)
		graphs = [altered(rng, data) for _ in range(rng.randint(2, 4))]
		try:
			find_anomalies(Dataset(graphs), norm)
		except ValueError:  # they are of another type now, or do not fit together
			continue
		return Dataset(graphs), norm


def anomalies() -> dict:
	rng = random.Random(20)
	cases = []
	for i in range(200):
		one = i < 150
		data, norm = random_anomaly_case(rng) if one else random_collection(rng)
		data = Dataset(data) if one else data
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
				g = data[a.graph]
				word = extra_code.encode(attachment_of(g, a.vertices, a.extra_edge))
			rows.append(
				{
					"place": place(a),
					"graph": a.graph,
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
				"data": format_dataset(data),
				"norm": text(norm),
				**options,
				"num_instances": found.num_instances,
				"num_covered": found.num_covered,
				"num_graphs": found.num_graphs,
				"num_extras": len(found.extras),
				"anomalies": rows,
				"weighed": scores([*weighed.anomalies, *weighed.extras]),
				"by_bits": scores(bits.by_bits()),
				"limit_error": error,
			}
		)
	return {"cases": cases}


MULTI = """itgm graph 1
alphabets 3 1 0
graph 6
v 0 0 1
v 1 1
v 2 0
v 3 1 2
v 4 0 1
v 5 0
u 0 1 : 0
u 2 3 : 0
u 4 5 : 0
"""
MULTI_NORM = """itgm graph 1
alphabets 3 1 0
graph 2
v 0 0
v 1 1 2
u 0 1 : 0
"""
TWO_GRAPHS = """itgm dataset 1
alphabets 1 0 0
graph 2
v 0 0
v 1 0
u 0 1
graph 2
v 0 0
v 1 0
u 0 1
"""

DIFFERENT = """itgm dataset 1
alphabets 1 0 0
graph 2
v 0 0
v 1 0
u 0 1
graph 2
u 0 1
"""

COMMANDS = """
itgm mine orders.itgm --output run
itgad run
itgad run --top 1
itgad run --score bits
itgad run --score bits --theoretical --kind missing --kind extra
itgad run --kind changed --max-changes 2
itgad run --kind extra --cost extra-vertex=.5 --cost extra-edge=3.25
itgad run --overlap --top 20
itgad run --pattern 11
itgad run --cost missing-edge=0.25 --cost missing-vertex=0.25
itgad orders.itgm norm.itgm --max-changes 2
itgad orders.itgm - --kind missing
itgad multi.itgm multi-norm.itgm
itgad multi.itgm multi-norm.itgm --kind changed --overlap
itgad multigraph-labeling.itgm - --max-changes 2 --overlap
itgad - orders.itgm
itgad - -
itgad --version
itgad run --pattern 99
itgad run --max-changes 0
itgad run --max-instances 1
itgad run --max-instances 5 --max-changes 3 --overlap
itgad orders.itgm
itgad orders.itgm norm.itgm --pattern 1
itgad two.itgm two.itgm
itgad two.itgm two.itgm --graph 0 --pattern-graph 1
itgad mixed.itgm two.itgm --pattern-graph 1
itgad missing.itgm norm.itgm
itgad missing
itgm mine two.itgm --output two
itgad two
itgm mine molecules.itgm --output shared
itgad shared --max-changes 2
itgad shared --score bits --max-changes 2
itgad molecules.itgm norm.itgm --graph 6
itgad
itgad run --cost edge=1
itgad run --cost missing-edge=0
itgad run --cost missing-edge=1e3
itgad run --kind new
"""


def cli() -> dict:
	"""Command lines of ``itgad``, after those of ``itgm`` that write its input."""
	files = {
		name: (DOC_EXAMPLES / name.split(".")[0] / name).read_text(encoding="utf-8")
		for name in (
			"orders.itgm",
			"orders.labels",
			"multigraph-labeling.itgm",
			"molecules.itgm",
			"molecules.labels",
		)
	}
	norm = "itgm graph 1\ngraph 3\nv 0 0\nv 1 2\nv 2 3\nd 0 -> 1\nd 0 -> 2\n"
	files |= {"norm.itgm": norm, "two.itgm": TWO_GRAPHS}
	files |= {"mixed.itgm": DIFFERENT}
	files |= {"multi.itgm": MULTI, "multi-norm.itgm": MULTI_NORM}
	old = Path.cwd()
	steps = []
	with TemporaryDirectory() as folder:
		os.chdir(folder)
		try:
			for name, content in files.items():
				Path(name).write_text(content, encoding="utf-8", newline="\n")
			for line in COMMANDS.strip().split("\n"):
				tool, *args = line.split()
				stdin = ""
				if "-" in args:
					stdin = norm
				if args[:1] == ["multigraph-labeling.itgm"]:
					stdin = "itgm graph 1\ngraph 2\nv 0 0\nv 1 1\nu 0 1 : 0\n"
				r = run(args, stdin, main) if tool == "itgad" else run(args, stdin)
				step = {"tool": tool, "args": args, "stdin": stdin, "status": r.status}
				if r.status != 2:
					step |= {"stdout": r.out, "stderr": r.err}
				steps.append(step)
		finally:
			os.chdir(old)
	return {
		"description": "Command lines of itgad, and of itgm for its results folders, "
		"run one after another in a folder with these files. For status 2 (a bad "
		"command line) only the status is given, since the usage text differs.",
		"files": files,
		"steps": steps,
	}

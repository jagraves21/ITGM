"""Tests for docs/theory/: the codewords and the canonical forms they state.

The canonical forms are re-implemented here straight from docs/theory/encoding.md,
without pruning, and checked against the library, so the document stays exact
enough to reimplement from. Also checks that every example folder is complete,
listed and pictured, and that its files match the listings in
docs/guide/file-formats.md.
"""

import itertools
import re
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import given

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.codes import GraphCode, canonical_order
from itgm.io import read_dataset, read_graph
from tests.strategies import graphs

DOCS = Path(__file__).parents[2] / "docs"
EXAMPLES = DOCS / "examples"


def doc(name: str) -> str:
	return (DOCS / name).read_text(encoding="utf-8")


# -- examples: one folder per example graph --------------------------------------------


def example_names() -> set[str]:
	return {p.parent.name for p in EXAMPLES.glob("*/*.itgm")}


def example_file(name: str, suffix: str = ".itgm") -> Path:
	return EXAMPLES / name / f"{name}{suffix}"


def test_every_example_folder_is_complete():
	"""Each folder holds <name>.itgm, its figure <name>.tex and the rendered SVG."""
	folders = {p.name for p in EXAMPLES.iterdir() if p.is_dir()}
	assert folders == example_names()
	for name in folders:
		for suffix in (".itgm", ".tex", ".svg"):
			assert example_file(name, suffix).is_file(), (name, suffix)
		assert {p.name for p in (EXAMPLES / name).glob("*.tex")} == {f"{name}.tex"}


def test_example_files_read():
	for name in example_names():
		labels = example_file(name, ".labels")
		if labels.exists():
			read_dataset(example_file(name), labels=labels)
		else:
			read_dataset(example_file(name))


def test_every_example_is_in_the_examples_readme():
	readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
	listed = set(re.findall(r"^## \[`([\w-]+)`\]", readme, re.M))
	assert listed == example_names()


def test_every_example_is_pictured_in_the_theory():
	pages = ("graph-types", "compression", "anomalies")
	text = "".join(doc(f"theory/{page}.md") for page in pages)
	shown = set(re.findall(r"\(\.\./examples/([\w-]+)/\1\.svg\)", text))
	assert shown == example_names()


# -- theory/compression.md: the example and the experiments ----------------------------


def test_compression_examples_match_compress():
	"""The compression-* examples are M, M' and what compress() makes of them."""
	from itgm.compression import Mode, compress
	from tests.itgm.compression.helpers import (
		thesis_data,
		thesis_instances,
		thesis_pattern,
	)

	data, pattern = thesis_data(), thesis_pattern()
	assert read_graph(example_file("compression-data")) == data
	assert read_graph(example_file("compression-pattern")) == pattern
	for mode in (Mode.COLLAPSING, Mode.NON_COLLAPSING):
		c = compress(data, pattern, thesis_instances(), mode)
		assert read_graph(example_file(f"compression-{mode.value}")) == c.graph


def test_compression_experiments_output():
	"""compression-experiments.txt is what the experiments script prints."""
	script = DOCS / "theory" / "compression-experiments.py"
	result = subprocess.run(
		[sys.executable, str(script)],
		capture_output=True,
		text=True,
		check=True,
		cwd=DOCS.parent,
	)
	expected = (DOCS / "theory" / "compression-experiments.txt").read_text(
		encoding="utf-8"
	)
	assert result.stdout == expected


# -- guide/file-formats.md: the example files ------------------------------------------


def documented_examples() -> dict[str, str]:
	"""The ``.itgm`` text shown for some examples in file-formats.md."""
	pattern = r"<!-- example: ([\w-]+) -->\n```text\n(.*?)```"
	return dict(re.findall(pattern, doc("guide/file-formats.md"), re.DOTALL))


def test_shown_examples_match_their_files():
	shown = documented_examples()
	assert shown
	for name, text in shown.items():
		assert example_file(name).read_text(encoding="utf-8") == text


def test_every_example_is_listed_in_the_guide():
	listed = re.findall(
		r"^\| \[`([\w-]+)`\]\(\.\./examples/\1/\)", doc("guide/file-formats.md"), re.M
	)
	assert sorted(listed) == sorted(example_names())


# -- theory/encoding.md: codewords -----------------------------------------------------


def documented_codewords() -> list[tuple[str, str, int]]:
	table = doc("theory/encoding.md").split("<!-- codewords -->", 1)[1]
	rows = re.findall(r"^\| `([\w-]+)` \| `([01 ]+)` \| (\d+) \|$", table, re.M)
	return [(name, bits, int(n)) for name, bits, n in rows]


def test_codeword_table_covers_every_example():
	"""Except the collections, which are not one graph."""
	names = [name for name, _, _ in documented_codewords()]
	single = {n for n in example_names() if len(read_dataset(example_file(n))) == 1}
	assert sorted(names) == sorted(single)


@pytest.mark.parametrize(
	("name", "bits", "n"), documented_codewords(), ids=lambda x: str(x)[:20]
)
def test_documented_codewords(name, bits, n):
	g = read_graph(example_file(name))
	code = GraphCode(g.minimal_type(), g.alphabets)
	bits = bits.replace(" ", "")
	assert str(code.encode(g)) == bits
	assert code.length(g) == n == len(bits)


def test_worked_example():
	g = read_graph(example_file("graph"))
	# Vertices e, f, a, c, d, b; edges ef, ab, cd, bc, bd.
	assert canonical_order(g) == ((4, 5, 0, 2, 3, 1), (4, 0, 3, 1, 2))
	assert GraphCode(g.minimal_type(), g.alphabets).length(
		g, theoretical=True
	) == pytest.approx(39.841, abs=1e-3)


# -- theory/encoding.md: canonical forms, as documented --------------------------------


def relations(g: Graph) -> dict[tuple[int, int], int]:
	"""(vertex, edge) -> relation: 0 tail only, 2 undirected or head only, 3 both."""
	rel = {}
	for e, edge in enumerate(g.edges):
		if isinstance(edge, UndirectedEdge):
			for v in edge.vertices:
				rel[v, e] = 2
		else:
			for v in edge.tail | edge.head:
				rel[v, e] = (
					3
					if v in edge.tail and v in edge.head
					else (0 if v in edge.tail else 2)
				)
	return rel


def label_key(labels) -> tuple:
	return (len(labels), tuple(sorted(labels)))


def doc_refined_certificate(g: Graph) -> tuple:
	"""The certificate of the refined form, searching every tree as documented."""
	n, m = g.num_vertices, len(g.edges)
	rel = relations(g)
	kind = [0 if isinstance(e, UndirectedEdge) else 1 for e in g.edges]

	# Components: vertices joined through shared edges.
	comp = list(range(n))
	for _ in range(n):
		for e in range(m):
			members = [v for (v, f) in rel if f == e]
			low = min(comp[v] for v in members)
			for v in members:
				comp[v] = low

	def certificate(vorder: list[int], edges: list[int]) -> tuple:
		row = {v: i for i, v in enumerate(vorder)}
		column = {
			e: (
				kind[e],
				tuple(sorted((row[v], r) for (v, f), r in rel.items() if f == e)),
			)
			for e in edges
		}
		eorder = sorted(edges, key=lambda e: (column[e], label_key(g.edges[e].labels)))
		return (
			tuple(column[e] for e in eorder),
			tuple(label_key(g.vertex_labels[v]) for v in vorder),
			tuple(label_key(g.edges[e].labels) for e in eorder),
		)

	def component_search(vertices: list[int], edges: list[int]) -> tuple:
		"""(certificate, vertex order) of the best leaf of one component."""
		# Nodes: ("v", vertex) and ("e", edge).
		related = {("v", v): [] for v in vertices} | {("e", e): [] for e in edges}
		for (v, e), r in rel.items():
			if e in edges:
				related[("v", v)].append((("e", e), r))
				related[("e", e)].append((("v", v), r))

		def key(x):
			if x[0] == "v":
				return (0, label_key(g.vertex_labels[x[1]]))
			return (1 + kind[x[1]], label_key(g.edges[x[1]].labels))

		def refine(cells: list[list], queue: list[int]) -> list[list]:
			# Cells are lists of nodes; a cell is named by its position.
			cells = [list(c) for c in cells]
			waiting = list(queue)
			while waiting:
				s = waiting.pop(0)
				start = 0
				splitter = None
				for c in cells:
					if start == s:
						splitter = c
					start += len(c)
				counts = {}
				for x in related:
					found = [r for y, r in related[x] if y in splitter]
					counts[x] = (found.count(3), found.count(2), found.count(0))
				new_cells = []
				start = 0
				for c in cells:
					keys = sorted({counts[x] for x in c})
					parts = [[x for x in c if counts[x] == k] for k in keys]
					starts = []
					pos = start
					for part in parts:
						starts.append(pos)
						pos += len(part)
					if len(parts) > 1:
						if start in waiting:
							waiting += starts[1:]
						else:
							sizes = [len(part) for part in parts]
							largest = starts[sizes.index(max(sizes))]
							waiting += [t for t in starts if t != largest]
					new_cells += parts
					start += len(c)
				cells = new_cells
			return cells

		keys = sorted({key(x) for x in related})
		cells = [[x for x in related if key(x) == k] for k in keys]
		starts = []
		pos = 0
		for c in cells:
			starts.append(pos)
			pos += len(c)

		def search(cells: list[list]) -> tuple:
			target = next((c for c in cells if c[0][0] == "v" and len(c) > 1), None)
			if target is None:
				vorder = [c[0][1] for c in cells if c[0][0] == "v"]
				return (certificate(vorder, edges), vorder)
			i = cells.index(target)
			start = sum(len(c) for c in cells[:i])
			best = None
			for w in target:
				rest = [x for x in target if x != w]
				child = cells[:i] + [[w], rest] + cells[i + 1 :]
				found = search(refine(child, [start]))
				if best is None or found[0] < best[0]:
					best = found
			return best

		return search(refine(cells, starts))

	results = []
	for c in sorted(set(comp)):
		vs = [v for v in range(n) if comp[v] == c]
		es = [e for e in range(m) if comp[next(v for (v, f) in rel if f == e)] == c]
		results.append(component_search(vs, es))
	results.sort(key=lambda r: r[0])
	vorder = [v for _cert, vs in results for v in vs]
	return certificate(vorder, list(range(m)))


def certificate_of_order(g: Graph, vorder, eorder) -> tuple:
	rel = relations(g)
	row = {v: i for i, v in enumerate(vorder)}
	kind = [0 if isinstance(e, UndirectedEdge) else 1 for e in g.edges]
	column = [
		(
			kind[e],
			tuple(sorted((row[v], r) for (v, f), r in rel.items() if f == e)),
		)
		for e in range(len(g.edges))
	]
	return (
		tuple(column[e] for e in eorder),
		tuple(label_key(g.vertex_labels[v]) for v in vorder),
		tuple(label_key(g.edges[e].labels) for e in eorder),
	)


@given(graphs(max_vertices=5, max_edges=5))
def test_refined_form_matches_the_document(g):
	vorder, eorder = canonical_order(g, "refined")
	assert certificate_of_order(g, vorder, eorder) == doc_refined_certificate(g)


def doc_lexmin_key(g: Graph, vorder, eorder) -> tuple:
	# Cells: -1 (tail) < 0 (none) < +1 (undirected or head) < +-1 (both).
	symbol = {0: -1, 2: 1, 3: 2}
	rel = relations(g)
	cells = tuple(symbol.get(rel.get((v, e)), 0) for v in vorder for e in eorder)
	und = [e for e in eorder if isinstance(g.edges[e], UndirectedEdge)]
	dirs = [e for e in eorder if isinstance(g.edges[e], DirectedEdge)]
	return (
		cells,
		tuple(label_key(g.vertex_labels[v]) for v in vorder),
		tuple(label_key(g.edges[e].labels) for e in und),
		tuple(label_key(g.edges[e].labels) for e in dirs),
	)


@given(graphs(max_vertices=4, max_edges=4))
def test_lexmin_form_matches_the_document(g):
	und = g.undirected_edges()
	dirs = g.directed_edges()
	best = min(
		doc_lexmin_key(g, vorder, (*eu, *ed))
		for vorder in itertools.permutations(range(g.num_vertices))
		for eu in itertools.permutations(und)
		for ed in itertools.permutations(dirs)
	)
	assert doc_lexmin_key(g, *canonical_order(g, "lexmin")) == best

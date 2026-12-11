"""Tests for docs/theory/: the codewords and the canonical forms they state.

The canonical forms are re-implemented here straight from docs/theory/encoding.md,
without pruning, and checked against the library, so the document stays exact
enough to reimplement from. Also checks that every example folder is complete,
listed and pictured, and that its files match the listings in
docs/guide/file-formats.md.
"""

import itertools
import re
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
			read_graph(example_file(name))


def test_every_example_is_in_the_examples_readme():
	readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
	listed = set(re.findall(r"^## \[`([\w-]+)`\]", readme, re.M))
	assert listed == example_names()


def test_every_example_is_pictured_in_the_theory():
	text = doc("theory/graph-types.md")
	shown = set(re.findall(r"\(\.\./examples/([\w-]+)/\1\.svg\)", text))
	assert shown == example_names()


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
	names = [name for name, _, _ in documented_codewords()]
	assert sorted(names) == sorted(example_names())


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


def rank(keys: list) -> list[int]:
	distinct = sorted(set(keys))
	return [distinct.index(k) for k in keys]


def doc_refined_certificate(g: Graph) -> tuple:
	"""The smallest leaf certificate, by searching the whole tree as documented."""
	n, m = g.num_vertices, len(g.edges)
	rel = relations(g)
	# Items 0 .. n-1 are vertices, n .. n+m-1 are edges.
	incident = [[] for _ in range(n + m)]
	for (v, e), r in rel.items():
		incident[v].append((n + e, r))
		incident[n + e].append((v, r))

	def refine(colors: list[int]) -> list[int]:
		count = len(set(colors))
		while True:
			sigs = [
				(colors[x], sorted((r, colors[y]) for y, r in incident[x]))
				for x in range(n + m)
			]
			colors = rank([(c, tuple(s)) for c, s in sigs])
			if len(set(colors)) == count:
				return colors
			count = len(set(colors))

	def certificate(colors: list[int]) -> tuple:
		vorder = sorted(range(n), key=lambda v: colors[v])
		row = {v: i for i, v in enumerate(vorder)}
		kind = [0 if isinstance(e, UndirectedEdge) else 1 for e in g.edges]
		column = [
			(kind[e], tuple(sorted((row[v], r) for (v, f), r in rel.items() if f == e)))
			for e in range(m)
		]
		eorder = sorted(
			range(m), key=lambda e: (column[e], label_key(g.edges[e].labels))
		)
		return (
			tuple(column[e] for e in eorder),
			tuple(label_key(g.vertex_labels[v]) for v in vorder),
			tuple(label_key(g.edges[e].labels) for e in eorder),
		)

	def search(colors: list[int]) -> tuple:
		shared = sorted(
			{colors[v] for v in range(n) if colors[:n].count(colors[v]) > 1}
		)
		if not shared:
			return certificate(colors)
		cell = [v for v in range(n) if colors[v] == shared[0]]
		best = None
		for w in cell:
			child = [2 * c + 1 for c in colors]
			child[w] = 2 * colors[w]
			cert = search(refine(rank(child)))
			best = cert if best is None or cert < best else best
		return best

	keys = [(0, label_key(s)) for s in g.vertex_labels] + [
		(1 if isinstance(e, UndirectedEdge) else 2, label_key(e.labels))
		for e in g.edges
	]
	return search(refine(rank(keys)))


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

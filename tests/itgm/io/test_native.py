"""Tests for src/itgm/io/native.py."""

import io

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	FormatError,
	Graph,
	GraphBuilder,
	GraphError,
	LabelMap,
	LabelMaps,
	Part,
	UndirectedEdge,
)
from itgm.io import read_dataset, read_graph, write_dataset, write_graph
from itgm.io.native import format_dataset
from tests.strategies import graphs

EXAMPLE = """\
# A molecule fragment: C bonded to two H, plus one directed hyperedge.
itgm graph 1
alphabets 2 2 1
graph 4
v 0 0
v 1 1
v 2 1
v 3 0 1
u 0 1 : 0
u 0 2 : 1
d 0 1 -> 2 3 : 0
"""


def read(text: str) -> Dataset:
	return read_dataset(io.StringIO(text))


def example_graph() -> Graph:
	return Graph(
		4,
		[
			UndirectedEdge({0, 1}, 0),
			UndirectedEdge({0, 2}, 1),
			DirectedEdge({0, 1}, {2, 3}, 0),
		],
		[{0}, {1}, {1}, {0, 1}],
		Alphabets(2, 2, 1),
	)


def test_read_example():
	d = read(EXAMPLE)
	assert d.is_single
	assert d[0] == example_graph()
	assert d.label_maps == LabelMaps()


def test_write_example_round_trips():
	text = format_dataset(example_graph())
	assert text == "\n".join(EXAMPLE.splitlines()[1:]) + "\n"


def test_compact_and_spaced_syntax():
	d = read("itgm graph 1\ngraph 3\nd 0->1 2:1\nu 0 1:0 2  # comment\n")
	g = d[0]
	assert g.edges == (DirectedEdge(0, {1, 2}, 1), UndirectedEdge({0, 1}, {0, 2}))


def test_alphabets_inferred_when_absent():
	g = read("itgm graph 1\ngraph 2\nu 0 1 : 4\nd 1 -> 0 : 2\n")[0]
	assert g.alphabets == Alphabets(0, 5, 3)


def test_alphabets_inferred_across_a_dataset():
	d = read("itgm dataset 1\ngraph 1\nv 0 3\ngraph 1\nv 0 1\n")
	assert not d.is_single
	assert len(d) == 2
	assert d[0].alphabets == d[1].alphabets == Alphabets(4, 0, 0)


def test_unlabeled_graph_without_v_lines():
	g = read("itgm graph 1\ngraph 3\nu 0\nu 1 2\nu 1 2\n")[0]
	assert g.num_vertices == 3
	assert g.vertex_labels == (frozenset(),) * 3
	assert g.minimal_type().multi and g.minimal_type().loops


def test_edge_order_is_kept():
	text = "itgm graph 1\ngraph 3\nu 1 2\nu 0 1\nd 2 -> 0\n"
	g = read(text)[0]
	assert [type(e).__name__ for e in g.edges] == [
		"UndirectedEdge",
		"UndirectedEdge",
		"DirectedEdge",
	]
	assert g.edges[0] == UndirectedEdge({1, 2})
	assert format_dataset(g).splitlines()[3:] == text.splitlines()[2:]


def test_labels_file(tmp_path):
	graph_path, labels_path = tmp_path / "mol.itgm", tmp_path / "mol.labels"
	maps = LabelMaps(vertex=LabelMap(["C", "H"]), directed=LabelMap(["to"]))
	d = Dataset(example_graph(), maps)
	write_dataset(d, graph_path, labels=labels_path)
	assert read_dataset(graph_path, labels=labels_path) == d
	assert read_dataset(graph_path).label_maps == LabelMaps()


def test_labels_file_shorter_than_alphabet(tmp_path):
	graph_path, labels_path = tmp_path / "g.itgm", tmp_path / "g.labels"
	write_dataset(example_graph(), graph_path)
	labels_path.write_text("itgm labels 1\n[vertex]\n0 C\n")
	with pytest.raises(GraphError, match="vertex label map has 1 names"):
		read_dataset(graph_path, labels=labels_path)


def test_graph_helpers(tmp_path):
	path = tmp_path / "g.itgm"
	g = example_graph()
	write_graph(g, path)
	assert path.read_text().startswith("itgm graph 1\n")
	assert read_graph(path) == g
	with pytest.raises(GraphError):
		write_graph(Dataset(g), path)
	path.write_text("itgm dataset 1\ngraph 1\ngraph 1\n")
	with pytest.raises(GraphError, match="one graph"):
		read_graph(path)


def test_dataset_round_trip_keeps_kind():
	g = example_graph()
	for d in (Dataset(g), Dataset([g]), Dataset([g, Graph(1, alphabets=g.alphabets)])):
		assert read(format_dataset(d)) == d


@given(st.lists(graphs(), min_size=1, max_size=3), st.booleans())
def test_round_trip_random(gs, single):
	alphabets = Alphabets(*(max(g.alphabets.size(p) for g in gs) for p in Part))
	gs = [Graph(g.num_vertices, g.edges, g.vertex_labels, alphabets) for g in gs]
	d = Dataset(gs[0]) if single else Dataset(gs)
	back = read(format_dataset(d))
	assert back == d
	for a, b in zip(back, d, strict=True):
		assert a.edges == b.edges  # same order, not only the same multiset


def test_builder_graph_round_trip():
	b = GraphBuilder()
	b.add_vertices(3)
	b.add_arc([0, 1], [1, 2], [0, 3])
	b.add_edge(2)
	g = b.build()
	assert read(format_dataset(g))[0] == g


@pytest.mark.parametrize(
	("text", "message"),
	[
		("", "empty"),
		("# only a comment\n", "empty"),
		("graph 1\n", "line 1: expected the header"),
		("itgm graph 2\ngraph 1\n", "version"),
		("itgm graphs 1\n", "header"),
		("itgm graph 1\n", "no 'graph' line"),
		("itgm graph 1\ngraph 1\ngraph 1\n", "line 3: a 'graph' file holds one"),
		("itgm graph 1\ngraph 0\n", "at least one vertex"),
		("itgm graph 1\ngraph x\n", "number of vertices"),
		("itgm graph 1\ngraph\n", "'graph' takes one number"),
		("itgm graph 1\nu 0\n", "before the first 'graph'"),
		("itgm graph 1\ngraph 1\nalphabets 1 1 1\n", "before the first graph"),
		("itgm graph 1\nalphabets 1 1\ngraph 1\n", "three sizes"),
		("itgm graph 1\nalphabets 1 1 1\nalphabets 1 1 1\n", "once"),
		("itgm graph 1\ngraph 2\nv 1 0\n", "expected vertex 0, got 1"),
		("itgm graph 1\ngraph 1\nv 0 0\nv 1 0\n", "vertex 1 does not exist"),
		("itgm graph 1\ngraph 1\nv\n", "needs a vertex"),
		("itgm graph 1\ngraph 2\nv 0 0\n", "line 2: the graph has 2 vertices"),
		("itgm graph 1\ngraph 2\nu 0 2\n", "line 3: vertex 2 does not exist"),
		("itgm graph 1\ngraph 2\nu : 0\n", "vertex set is empty"),
		("itgm graph 1\ngraph 2\nu 0 1 :\n", "followed by at least one label"),
		("itgm graph 1\ngraph 2\nu 0 : 1 : 2\n", "more than one ':'"),
		("itgm graph 1\ngraph 2\nu 0 -> 1\n", "use 'd'"),
		("itgm graph 1\ngraph 2\nd 0 1\n", "exactly one '->'"),
		("itgm graph 1\ngraph 2\nd 0 -> 1 -> 0\n", "exactly one '->'"),
		("itgm graph 1\ngraph 2\nd -> 1\n", "tail is empty"),
		("itgm graph 1\ngraph 2\nd 0 ->\n", "head is empty"),
		("itgm graph 1\ngraph 2\nu 0 -1\n", "integer >= 0"),
		("itgm graph 1\ngraph 2\nx 0\n", "unknown line type 'x'"),
		("itgm graph 1\ngraph 2\nu 0 : 1\nu 1\n", "line 2: graph starting here"),
		("itgm graph 1\nalphabets 0 1 0\ngraph 2\nu 0 : 1\n", "outside the alphabet"),
	],
)
def test_errors(text, message):
	with pytest.raises(FormatError, match=message):
		read(text)


def test_error_names_the_file(tmp_path):
	path = tmp_path / "bad.itgm"
	path.write_text("itgm graph 1\ngraph 1\nz\n")
	with pytest.raises(FormatError, match=r"bad\.itgm, line 3"):
		read_dataset(path)


def test_write_rejects_other_objects():
	with pytest.raises(GraphError):
		write_dataset("graph", io.StringIO())

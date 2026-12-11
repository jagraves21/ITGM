"""Tests for src/itgm/io/gspan.py."""

import io

import pytest

from itgm import (
	Dataset,
	DirectedEdge,
	FormatError,
	Graph,
	GraphError,
	GraphTypeError,
	LabelMap,
	LabelMaps,
	UndirectedEdge,
)
from itgm.io import read_gspan, write_gspan
from itgm.io.gspan import format_gspan

EXAMPLE = """\
t # 0
v 0 6
v 1 8
e 0 1 2
t # 1
v 0 8
t # -1
"""


def read(text: str) -> Dataset:
	return read_gspan(io.StringIO(text))


def test_read_example():
	d = read(EXAMPLE)
	assert not d.is_single
	assert len(d) == 2
	assert d.label_maps == LabelMaps(
		vertex=LabelMap(["6", "8"]), undirected=LabelMap(["2"])
	)
	assert d[0].edges == (UndirectedEdge({0, 1}, 0),)
	assert d[1].vertex_labels == (frozenset({1}),)


def test_round_trip():
	g = Graph(3, [UndirectedEdge({0, 1}, 0), UndirectedEdge(2, 1)], [{0}, {1}, {0}])
	d = Dataset([g, g], LabelMaps(vertex=LabelMap(["C", "O"])))
	text = format_gspan(d)
	assert text.startswith("t # 0\nv 0 C\nv 1 O\nv 2 C\ne 0 1 0\ne 2 2 1\nt # 1\n")
	back = read(text)
	assert back == Dataset(
		[g, g], LabelMaps(vertex=LabelMap(["C", "O"]), undirected=LabelMap(["0", "1"]))
	)


def test_write_unlabeled(tmp_path):
	path = tmp_path / "g.txt"
	write_gspan(Graph(2, [UndirectedEdge({0, 1})]), path, unlabeled="9")
	assert path.read_text() == "t # 0\nv 0 9\nv 1 9\ne 0 1 9\n"


def test_write_errors():
	with pytest.raises(GraphTypeError, match="undirected"):
		format_gspan(Graph(2, [DirectedEdge(0, 1)]))
	with pytest.raises(GraphTypeError, match="hyperedges"):
		format_gspan(Graph(3, [UndirectedEdge({0, 1, 2})]))
	with pytest.raises(GraphTypeError, match="one label"):
		format_gspan(Graph(1, vertex_labels=[{0, 1}]))
	with pytest.raises(GraphError, match="whitespace"):
		format_gspan(
			Dataset(Graph(1, vertex_labels=[{0}]), LabelMaps(vertex=LabelMap(["a b"])))
		)
	with pytest.raises(GraphError, match="unlabeled"):
		write_gspan(Graph(1), io.StringIO(), unlabeled="a b")


@pytest.mark.parametrize(
	("text", "message"),
	[
		("", "no graphs"),
		("v 0 1\n", "before the first 't # <id>'"),
		("t 0\n", "expected 't # <id>'"),
		("t # 0\n", "line 1: the graph has no vertices"),
		("t # 0\nv 1 a\n", "expected vertex id 0, got 1"),
		("t # 0\nv 0\n", "expected 'v <id> <label>'"),
		("t # 0\nv 0 a\ne 0 1 x\n", "vertex 1 has not been defined"),
		("t # 0\nv 0 a\ne 0 0\n", "expected 'e <id> <id> <label>'"),
		("t # 0\nv 0 a\nx\n", "unknown line type"),
		("t # 0\nv 0 a\nt # -1\nt # 1\n", "after the final"),
	],
)
def test_errors(text, message):
	with pytest.raises(FormatError, match=message):
		read(text)

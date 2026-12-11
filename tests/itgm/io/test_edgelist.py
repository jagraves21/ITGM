"""Tests for src/itgm/io/edgelist.py."""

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
from itgm.io import read_edgelist, write_edgelist
from itgm.io.edgelist import format_edgelist


def read(text: str, **kwargs) -> Dataset:
	return read_edgelist(io.StringIO(text), **kwargs)


def test_read_snap_style():
	d = read("# FromNodeId\tToNodeId\n10\t20\n20\t30\n30\t10\n", directed=True)
	assert d.is_single
	g = d[0]
	assert g.num_vertices == 3
	assert g.edges == (DirectedEdge(0, 1), DirectedEdge(1, 2), DirectedEdge(2, 0))


def test_read_labels_commas_and_comments():
	d = read("% konect\na,b,x\nb, c, y\nc c x\n")
	g = d[0]
	assert g.edges == (
		UndirectedEdge({0, 1}, 0),
		UndirectedEdge({1, 2}, 1),
		UndirectedEdge(2, 0),
	)
	assert d.label_maps.undirected == LabelMap(["x", "y"])


def test_round_trip(tmp_path):
	g = Graph(3, [UndirectedEdge({0, 1}, 0), UndirectedEdge({1, 2}, 1)])
	d = Dataset(g, LabelMaps(undirected=LabelMap(["x", "y"])))
	path = tmp_path / "g.txt"
	write_edgelist(d, path)
	assert path.read_text() == "0 1 x\n1 2 y\n"
	assert read_edgelist(path) == d
	h = Graph(2, [DirectedEdge(0, 1), DirectedEdge(1, 0)])
	assert read(format_edgelist(h), directed=True)[0] == h


def test_write_errors():
	with pytest.raises(GraphTypeError, match="mix"):
		format_edgelist(Graph(2, [UndirectedEdge({0, 1}), DirectedEdge(0, 1)]))
	with pytest.raises(GraphTypeError, match="hyperedges"):
		format_edgelist(Graph(3, [UndirectedEdge({0, 1, 2})]))
	with pytest.raises(GraphTypeError, match="vertex labels"):
		format_edgelist(Graph(1, vertex_labels=[{0}]))
	with pytest.raises(GraphTypeError, match="one label"):
		format_edgelist(Graph(2, [UndirectedEdge({0, 1}, {0, 1})]))
	with pytest.raises(GraphError, match="one graph"):
		format_edgelist(Dataset([Graph(1), Graph(1)]))
	assert format_edgelist(Graph(1)) == ""


@pytest.mark.parametrize(
	("text", "message"),
	[
		("", "no edges"),
		("# nothing\n", "no edges"),
		("1\n", "line 1: expected"),
		("1 2 3 4\n", "expected"),
		("1 2 x\n2 3\n", "some elements are labeled"),
	],
)
def test_errors(text, message):
	with pytest.raises(FormatError, match=message):
		read(text)

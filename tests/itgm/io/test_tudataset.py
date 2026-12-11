"""Tests for src/itgm/io/tudataset.py."""

import pytest

from itgm import FormatError, LabelMap, UndirectedEdge
from itgm.io import read_tudataset


def write_dataset(folder, name="TOY", **files):
	folder.mkdir(exist_ok=True)
	for key, text in files.items():
		(folder / f"{name}_{key}.txt").write_text(text)
	return folder


TOY = {
	# Graph 1: nodes 1-3, a path 1-2-3. Graph 2: nodes 4-5, an edge and a loop.
	"A": "1, 2\n2, 1\n2, 3\n3, 2\n4, 5\n5, 4\n5, 5\n",
	"graph_indicator": "1\n1\n1\n2\n2\n",
}


def test_read_unlabeled(tmp_path):
	d = read_tudataset(write_dataset(tmp_path / "TOY", **TOY))
	assert not d.is_single
	assert [g.num_vertices for g in d] == [3, 2]
	assert d[0].edges == (UndirectedEdge({0, 1}), UndirectedEdge({1, 2}))
	# Each edge is listed in both directions; a loop is listed once.
	assert d[1].edges == (UndirectedEdge({0, 1}), UndirectedEdge(1))
	assert d.label_maps.vertex is None


def test_read_labels(tmp_path):
	folder = write_dataset(
		tmp_path / "data",
		name="TOY",
		node_labels="3\n1\n3\n1\n1\n",
		edge_labels="0\n0\n1\n1\n0\n0\n2\n",
		**TOY,
	)
	d = read_tudataset(folder, name="TOY")
	assert d.label_maps.vertex == LabelMap(["3", "1"])
	assert d.label_maps.undirected == LabelMap(["0", "1", "2"])
	assert d[0].vertex_labels == (frozenset({0}), frozenset({1}), frozenset({0}))
	assert d[0].edges == (UndirectedEdge({0, 1}, 0), UndirectedEdge({1, 2}, 1))
	assert d[1].edges[-1].labels == frozenset({2})


@pytest.mark.parametrize(
	("files", "message"),
	[
		({"A": "1, 2\n", "graph_indicator": "1\n1\n"}, "not listed in both"),
		({"A": "1, 2\n2, 1\n", "graph_indicator": "1\n2\n"}, "different graphs"),
		({"A": "1, 3\n", "graph_indicator": "1\n1\n"}, "node 3 does not exist"),
		({"A": "1\n", "graph_indicator": "1\n"}, "expected 'row, col'"),
		({"A": "", "graph_indicator": "2\n"}, "start at 1"),
		({"A": "", "graph_indicator": "1\n3\n"}, "increase by 1"),
		({"A": "", "graph_indicator": ""}, "no nodes"),
		({"A": "", "graph_indicator": "1 2\n"}, "one value per line"),
		({"A": "", "graph_indicator": "x\n"}, "graph id"),
		({"A": "", "graph_indicator": "1\n", "node_labels": ""}, "0 labels for 1"),
		(
			{"A": "1, 2\n2, 1\n", "graph_indicator": "1\n1\n", "edge_labels": "0\n"},
			"1 labels for 2 edges",
		),
		(
			{
				"A": "1, 2\n2, 1\n",
				"graph_indicator": "1\n1\n",
				"edge_labels": "0\n1\n",
			},
			"same label both ways",
		),
	],
)
def test_errors(tmp_path, files, message):
	with pytest.raises(FormatError, match=message):
		read_tudataset(write_dataset(tmp_path / "TOY", **files))


def test_missing_required_file(tmp_path):
	with pytest.raises(FileNotFoundError):
		read_tudataset(write_dataset(tmp_path / "TOY", A=""))

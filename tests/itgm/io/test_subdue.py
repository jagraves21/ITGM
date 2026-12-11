"""Tests for src/itgm/io/subdue.py."""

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
from itgm.io import read_subdue, write_subdue
from itgm.io.subdue import format_subdue

EXAMPLE = """\
% two examples
XP
v 1 C
v 2 "two words"   % a comment
e 1 2 bond
u 2 2 loop
XN
v 1 H
XP
v 1 H
d 1 1 self
"""


def read(text: str, **kwargs) -> Dataset:
	return read_subdue(io.StringIO(text), **kwargs)


def test_read_positive_examples():
	d = read(EXAMPLE)
	assert not d.is_single
	assert len(d) == 2
	assert d.label_maps.vertex == LabelMap(["C", "two words", "H"])
	assert d.label_maps.directed == LabelMap(["bond", "self"])
	assert d.label_maps.undirected == LabelMap(["loop"])
	g0, g1 = d
	assert g0.vertex_labels == (frozenset({0}), frozenset({1}))
	assert g0.edges == (DirectedEdge(0, 1, 0), UndirectedEdge(1, 0))
	assert g1.edges == (DirectedEdge(0, 0, 1),)


def test_read_negative_examples():
	d = read(EXAMPLE, negative=True)
	assert len(d) == 1
	assert d[0].vertex_labels == (frozenset({2}),)


def test_e_as_undirected():
	g = read(EXAMPLE, e_directed=False)[0]
	assert g.edges[0] == UndirectedEdge({0, 1}, 0)


def test_file_without_markers_is_a_single_graph():
	d = read("v 1 a\nv 2 b\nu 1 2 x\n")
	assert d.is_single
	assert d[0].num_vertices == 2


def test_round_trip():
	g = Graph(
		3,
		[UndirectedEdge({0, 1}, 0), DirectedEdge(2, 1, 0), UndirectedEdge(2, 1)],
		[{0}, {1}, {0}],
	)
	maps = LabelMaps(
		vertex=LabelMap(["C", 'say "hi" 100%']),
		undirected=LabelMap(["a", "b"]),
		directed=LabelMap(["c"]),
	)
	for d in (Dataset(g, maps), Dataset([g, g], maps)):
		assert read(format_subdue(d)) == d


def test_write_unlabeled_and_integer_labels(tmp_path):
	g = Graph(2, [DirectedEdge(0, 1, 3)])
	path = tmp_path / "g.g"
	write_subdue(g, path, unlabeled="none")
	assert path.read_text() == "v 1 none\nv 2 none\nd 1 2 3\n"
	assert read_subdue(path).label_maps.directed == LabelMap(["3"])


def test_write_errors():
	with pytest.raises(GraphTypeError, match="hyperedges"):
		format_subdue(Graph(3, [UndirectedEdge({0, 1, 2})]))
	with pytest.raises(GraphTypeError, match="vertex labels are multi"):
		format_subdue(Graph(1, vertex_labels=[{0, 1}]))
	with pytest.raises(GraphError, match="unlabeled"):
		write_subdue(Graph(1), io.StringIO(), unlabeled="")


@pytest.mark.parametrize(
	("text", "kwargs", "message"),
	[
		("", {}, "no graphs"),
		("XP\n", {}, "no vertices"),
		("XP\nv 1 a\n", {"negative": True}, "no negative examples"),
		("XP x\n", {}, "takes no arguments"),
		("v 1\n", {}, "expected 'v <id> <label>'"),
		("v 2 a\n", {}, "expected vertex id 1, got 2"),
		("v 1 a\nu 1 2 x\n", {}, "line 2: vertex 2 has not been defined"),
		("v 1 a\nu 1 1\n", {}, "expected 'u <id> <id> <label>'"),
		("v 1 a\nq 1\n", {}, "unknown line type"),
		('v 1 "a\n', {}, "line 1"),
		("v 1 a\nv 2 b\nu 1 2 x\nd 1 2 y\nXP\nv 1 a\n", {}, None),
	],
)
def test_errors(text, kwargs, message):
	if message is None:  # a valid file, for contrast
		read(text, **kwargs)
		return
	with pytest.raises(FormatError, match=message):
		read(text, **kwargs)

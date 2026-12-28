"""Tests for src/itgm/io/instances.py."""

import io

import pytest
from hypothesis import given, settings

from itgm import Graph, GraphError, UndirectedEdge
from itgm.compression import Instance, find_in_collection, find_instances
from itgm.errors import FormatError
from itgm.io import (
	read_collection_instances,
	read_instances,
	write_collection_instances,
	write_instances,
)
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import collection_cases, compression_cases

TEXT = "itgm instances 1\ni 0 1 2 3 : 1 2 3 4\ni 7 8 9 10 : 10 11 12 13\n"


def read(text, data=None, pattern=None):
	return read_instances(
		io.StringIO(text), data or thesis_data(), pattern or thesis_pattern()
	)


def test_example():
	out = io.StringIO()
	write_instances(thesis_instances(), out)
	assert out.getvalue() == TEXT
	assert read(TEXT) == thesis_instances()


def test_edges_are_filled_in_and_comments_skipped():
	text = "# two\nitgm instances 1\n\ni 0 1 2 3 # first\ni 7 8 9 10\n"
	assert read(text) == thesis_instances()


def test_instances_may_overlap():
	assert len(read("itgm instances 1\ni 0 1 2 3\ni 4 5 2 3\n")) == 2


def test_no_instances():
	assert read("itgm instances 1\n") == []


@settings(deadline=None)
@given(compression_cases())
def test_round_trip(case):
	data, pattern, _ = case
	found = find_instances(data, pattern)
	out = io.StringIO()
	write_instances(found, out)
	if pattern.num_edges():
		assert read(out.getvalue(), data, pattern) == found
	else:
		assert [x.vertices for x in read(out.getvalue(), data, pattern)] == [
			x.vertices for x in found
		]


@pytest.mark.parametrize(
	("text", "message"),
	[
		("", "the file is empty"),
		("i 0 1 2 3\n", "line 1: expected the header 'itgm instances 1'"),
		("itgm instances 1\nx 0\n", "line 2: unknown line type 'x'"),
		("itgm instances 1\ni 0 1 a 3\n", "line 2: a vertex must be an integer"),
		("itgm instances 1\ni 0 1 2 3 :\n", "followed by at least one edge"),
		("itgm instances 1\ni 0 1 2 3 : 1 : 2\n", "an edge must be an integer"),
		("itgm instances 1\ni 0 1 2 99\n", "vertex 99 does not exist; the data has 11"),
		("itgm instances 1\ni 0 1 2\n", "3 vertices are given"),
		("itgm instances 1\ni 0 1 2 : 1 2 3 4\n", "maps 3 vertices"),
		("itgm instances 1\ni 0 1 2 4\n", "no edge of the data matches"),
		("itgm instances 1\ni 0 1 2 3 : 1 2 3 5\n", "not the image of pattern edge 3"),
	],
)
def test_errors(text, message):
	with pytest.raises(FormatError) as info:
		read(text)
	assert message in str(info.value)


def test_unclear_edges_name_the_line():
	data = Graph(2, [UndirectedEdge((0, 1))] * 2)
	pattern = Graph(2, [UndirectedEdge((0, 1))])
	with pytest.raises(FormatError, match="line 2: more than one choice of edges"):
		read("itgm instances 1\ni 0 1\n", data, pattern)


def test_write_checks_its_input():
	with pytest.raises(GraphError, match="expected an Instance"):
		write_instances([Instance([0]), "x"], io.StringIO())


def read_two(text):
	graphs = [thesis_data(), thesis_data()]
	return read_collection_instances(io.StringIO(text), graphs, thesis_pattern())


def test_a_collection():
	first, second = thesis_instances()
	text = "itgm instances 1\ngraph 1\ni 0 1 2 3\ngraph 0\ngraph 1\ni 7 8 9 10\n"
	assert read_two(text) == [[], [first, second]]
	out = io.StringIO()
	write_collection_instances([[first], []], out)
	assert out.getvalue() == "itgm instances 1\ngraph 0\ni 0 1 2 3 : 1 2 3 4\n"
	assert read_two(out.getvalue()) == [[first], []]


@pytest.mark.parametrize(
	("line", "message"),
	[
		("i 0 1 2 3", "a 'graph' line must come before the first instance"),
		("graph", "expected 'graph' and a graph's number"),
		("graph 0 1", "expected 'graph' and a graph's number"),
		("graph 2", "graph 2 does not exist; the data has 2"),
		("graph x", "a graph"),
	],
)
def test_bad_collection_files(line, message):
	with pytest.raises(FormatError, match=message) as error:
		read_two(f"itgm instances 1\n{line}\n")
	assert "line 2: " in str(error.value)


def test_a_collection_file_is_not_about_one_graph():
	with pytest.raises(FormatError, match="in a collection, not one graph"):
		read("itgm instances 1\ngraph 0\ni 0 1 2 3\n")


@settings(deadline=None)
@given(collection_cases())
def test_collection_round_trip(case):
	data, pattern, _ = case
	found = find_in_collection(data, pattern)
	out = io.StringIO()
	write_collection_instances(found, out)
	back = read_collection_instances(io.StringIO(out.getvalue()), data, pattern)
	assert back == found

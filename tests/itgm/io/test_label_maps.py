"""Tests for src/itgm/io/label_maps.py."""

import io

import pytest

from itgm import FormatError, GraphError, LabelMap, LabelMaps
from itgm.io import read_label_maps, write_label_maps

EXAMPLE = """\
itgm labels 1
[vertex]
0 C
1 H
[undirected]
0 single bond
1 double bond
[directed]
0 donates
"""

MAPS = LabelMaps(
	vertex=LabelMap(["C", "H"]),
	undirected=LabelMap(["single bond", "double bond"]),
	directed=LabelMap(["donates"]),
)


def read(text: str) -> LabelMaps:
	return read_label_maps(io.StringIO(text))


def write(maps: LabelMaps) -> str:
	out = io.StringIO()
	write_label_maps(maps, out)
	return out.getvalue()


def test_read_example():
	assert read(EXAMPLE) == MAPS


def test_write_example():
	assert write(MAPS) == EXAMPLE


def test_missing_and_empty_sections():
	assert write(LabelMaps()) == "itgm labels 1\n"
	assert read("itgm labels 1\n") == LabelMaps()
	maps = LabelMaps(directed=LabelMap([]))
	assert read(write(maps)) == maps


def test_comments_whitespace_and_tabs():
	text = "# names\n\nitgm  labels 1\n [vertex] \n0\tC  # not a comment\n  1   H \n"
	assert read(text) == LabelMaps(vertex=LabelMap(["C  # not a comment", "H"]))


def test_round_trip_file(tmp_path):
	path = tmp_path / "x.labels"
	write_label_maps(MAPS, path)
	assert read_label_maps(path) == MAPS


def test_non_string_names_come_back_as_strings():
	maps = LabelMaps(vertex=LabelMap([7, (1, 2)]))
	assert read(write(maps)) == LabelMaps(vertex=LabelMap(["7", "(1, 2)"]))


@pytest.mark.parametrize("name", ["", " x", "x ", "#x", "a\nb", "a\rb"])
def test_write_rejects_bad_names(name):
	with pytest.raises(GraphError, match="cannot be written"):
		write(LabelMaps(vertex=LabelMap([name])))


def test_write_rejects_names_that_print_the_same():
	with pytest.raises(GraphError, match="both written as '1'"):
		write(LabelMaps(undirected=LabelMap([1, "1"])))


def test_write_rejects_other_objects():
	with pytest.raises(GraphError):
		write_label_maps({"vertex": ["C"]}, io.StringIO())


@pytest.mark.parametrize(
	("text", "message"),
	[
		("", "empty"),
		("[vertex]\n", "line 1: expected the header"),
		("itgm labels 2\n", "expected the header"),
		("itgm labels 1\n0 C\n", "must follow a section"),
		("itgm labels 1\n[vertex\n", "bad section header"),
		("itgm labels 1\n[edges]\n", "unknown section"),
		("itgm labels 1\n[vertex]\n[vertex]\n", "appears twice"),
		("itgm labels 1\n[vertex]\n1 C\n", "expected label 0, got 1"),
		("itgm labels 1\n[vertex]\nx C\n", "integer >= 0"),
		("itgm labels 1\n[vertex]\n0\n", "has no name"),
		("itgm labels 1\n[vertex]\n0 C\n1 C\n", "duplicate label name"),
	],
)
def test_errors(text, message):
	with pytest.raises(FormatError, match=message):
		read(text)

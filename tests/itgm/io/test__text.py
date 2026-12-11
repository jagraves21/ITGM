"""Tests for src/itgm/io/_text.py."""

import io

import pytest

from itgm import Dataset, FormatError, Graph, GraphError, LabelMap, Part
from itgm.io._text import (
	Assembler,
	Location,
	Names,
	as_dataset,
	label_text,
	open_dest,
	open_source,
	parse_int,
)


def test_open_source_and_dest_with_paths_and_streams(tmp_path):
	path = tmp_path / "x.txt"
	with open_dest(path) as f:
		f.write("hello\n")
	with open_source(path) as (f, name):
		assert f.read() == "hello\n"
		assert name == str(path)
	stream = io.StringIO("hi")
	with open_source(stream) as (f, name):
		assert f is stream
		assert name == "<stream>"
	out = io.StringIO()
	with open_dest(out) as f:
		f.write("x")
	assert not out.closed
	assert out.getvalue() == "x"


def test_location_error_messages():
	loc = Location("g.itgm")
	loc.line = 3
	assert str(loc.error("bad")) == "g.itgm, line 3: bad"
	assert str(loc.error("bad", 0)) == "g.itgm: bad"
	assert isinstance(loc.error("bad"), FormatError)


@pytest.mark.parametrize("token", ["-1", "1.5", "x", "", "²"])
def test_parse_int_rejects(token):
	with pytest.raises(FormatError):
		parse_int(token, Location("f"), "n")


def test_parse_int():
	assert parse_int("042", Location("f"), "n") == 42


def test_as_dataset():
	g = Graph(1)
	assert as_dataset(g) == Dataset(g)
	d = Dataset([g])
	assert as_dataset(d) is d
	with pytest.raises(GraphError):
		as_dataset("nope")


def test_names_first_appearance():
	names = Names()
	assert [names(x) for x in ["b", "a", "b", "c"]] == [0, 1, 0, 2]
	assert len(names) == 3
	assert names.label_map() == LabelMap(["b", "a", "c"])
	assert Names().label_map() is None


def test_assembler_shares_alphabets():
	asm = Assembler()
	a = asm.label(Part.VERTEX, "C")
	b = asm.label(Part.VERTEX, "H")
	asm.add(1, [frozenset({a})], [], "g0")
	asm.add(1, [frozenset({b})], [], "g1")
	d = asm.build(single=False)
	assert len(d) == 2
	assert d[0].alphabets == d[1].alphabets
	assert d.label_maps.vertex == LabelMap(["C", "H"])
	assert d.label_maps.undirected is None


def test_assembler_errors():
	with pytest.raises(FormatError, match="no graphs"):
		Assembler().build(single=True)
	asm = Assembler()
	asm.add(1, [frozenset({0}), frozenset()], [], "here")
	with pytest.raises(FormatError, match="here"):
		asm.build(single=True)


def test_label_text():
	assert label_text(3, None) == "3"
	assert label_text(1, LabelMap(["a", "b"])) == "b"
	with pytest.raises(GraphError, match="whitespace"):
		label_text(0, LabelMap(["a b"]))

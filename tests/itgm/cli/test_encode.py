"""Tests for src/itgm/cli/encode.py."""

import pytest

from itgm import Alphabets, Dataset, Directedness, GraphType, Labeling
from itgm.codes import CodeConfig, EliasGamma, GraphCode, KPlus1, encode
from itgm.io import read_dataset, read_graph, write_dataset
from tests.docs.test_docs import documented_codewords
from tests.itgm.cli.run import doc_example, example, run


@pytest.mark.parametrize(("name", "bits", "n"), documented_codewords())
def test_documented_codewords(name, bits, n):
	r = run(["encode", doc_example(name)])
	assert r.status == 0
	assert r.out == bits.replace(" ", "") + "\n"


def test_parts():
	r = run(["encode", example("path"), "--parts"])
	assert r.out == (
		"vertex count           01100\n"
		"undirected edge count  01100\n"
		"I+                     011000110110101\n"
	)


def test_parts_of_an_empty_part_print_its_name_alone():
	r = run(["encode", example("labeled-mixed"), "--parts"])
	assert r.out.splitlines()[-1] == "directed labels"


def test_code_settings_are_used():
	g = read_graph(example("path"))
	config = CodeConfig(KPlus1(), "lexmin", EliasGamma())
	argv = ["--integer-code", "gamma", "--count-code", "k+1", "--canonical", "lexmin"]
	r = run(["encode", example("path"), *argv])
	assert r.out == f"{encode(g, config=config)}\n"


def test_type_flags_view_the_graph():
	g = read_graph(example("path"))
	r = run(["encode", example("path"), "--mixed", "--vertex-labels", "multi"])
	t = GraphType(Directedness.MIXED, vertex_labeling=Labeling.MULTI)
	assert r.out == f"{GraphCode(t, g.as_type(t).alphabets).encode(g.as_type(t))}\n"
	# The views table: mixed adds 1 bit, multi-labeled vertices add 1 more.
	assert len(r.out.strip()) == 25 + 2


def test_alphabets_option():
	r = run(["encode", example("labeled-path"), "--alphabets", "4,2,0"])
	assert r.status == 0
	g = read_graph(example("labeled-path"))
	code = GraphCode(g.minimal_type(), Alphabets(4, 2, 0))
	assert r.out == f"{code.encode(g)}\n"


def test_alphabets_too_small():
	r = run(["encode", example("labeled-path"), "--alphabets", "1,2,0"])
	assert r.status == 1
	assert "outside the code's alphabet" in r.err


def test_type_too_small_is_impossible():
	"""Flags only turn features on, so every requested type fits the graph."""
	assert run(["encode", example("mixed")]).status == 0


def test_dataset_one_line_per_graph_and_graph_option(tmp_path):
	g = read_dataset(example("path"))[0]
	h = read_dataset(example("directed"))[0]
	path = tmp_path / "d.itgm"
	write_dataset(Dataset([g, h]), path)
	lines = run(["encode", str(path)]).out.splitlines()
	t = Dataset([g, h]).minimal_type()
	code = GraphCode(t, g.alphabets)
	assert lines == [str(code.encode(g)), str(code.encode(h))]
	assert run(["encode", str(path), "--graph", "1"]).out.splitlines() == lines[1:]
	parts = run(["encode", str(path), "--parts"]).out
	assert parts.startswith("graph 0\n") and "\n\ngraph 1\n" in parts
	assert run(["encode", str(path), "--graph", "2"]).status == 1

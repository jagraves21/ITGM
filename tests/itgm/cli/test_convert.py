"""Tests for src/itgm/cli/convert.py."""

import tempfile
from pathlib import Path

import pytest
from hypothesis import given

from itgm.cli import convert
from itgm.codes import is_isomorphic
from itgm.io import read_dataset, write_dataset
from tests.itgm.cli.run import EXAMPLES, example, run
from tests.strategies import graphs

NAMES = sorted(p.stem for p in EXAMPLES.glob("*.itgm"))


@pytest.mark.parametrize("name", NAMES)
def test_itgm_round_trip(name, tmp_path):
	out = tmp_path / f"{name}.itgm"
	assert run(["convert", example(name), str(out)]).status == 0
	labels = EXAMPLES / f"{name}.labels"
	original = read_dataset(example(name), labels if labels.exists() else None)
	copy = tmp_path / f"{name}.labels"
	assert read_dataset(out, copy if copy.exists() else None) == original


def test_subdue_keeps_names(tmp_path):
	g = tmp_path / "a.g"
	assert run(["convert", example("labeled-mixed"), str(g)]).status == 0
	back = tmp_path / "back.itgm"
	assert run(["convert", str(g), str(back)]).status == 0
	data = read_dataset(back, tmp_path / "back.labels")
	original = read_dataset(example("labeled-mixed"), EXAMPLES / "labeled-mixed.labels")
	assert is_isomorphic(data[0], original[0])
	assert data.label_maps == original.label_maps


@pytest.mark.parametrize(
	("name", "suffix", "flags"),
	[
		("labeled-path", ".gspan", []),
		("path", ".edges", []),
		("directed", ".edges", ["--edgelist-directed"]),
	],
)
def test_other_formats_round_trip(name, suffix, flags, tmp_path):
	out, back = tmp_path / f"a{suffix}", tmp_path / "back.itgm"
	assert run(["convert", example(name), str(out)]).status == 0
	assert run(["convert", str(out), str(back), *flags]).status == 0
	assert is_isomorphic(read_dataset(back)[0], read_dataset(example(name))[0])


def test_edgelist_directed(tmp_path):
	edges = tmp_path / "a.edges"
	edges.write_text("a b\nb c\n", encoding="utf-8")
	r = run(["info", str(edges), "--edgelist-directed"])
	assert "0 undirected, 2 directed" in r.out
	r = run(["info", str(edges)])
	assert "2 undirected, 0 directed" in r.out


def test_writing_a_format_that_cannot_hold_the_graph_fails(tmp_path):
	r = run(["convert", example("hypergraph"), str(tmp_path / "a.gspan")])
	assert r.status == 1
	assert r.err.startswith("itgm convert: error: ")


def test_graphml_round_trip(tmp_path):
	pytest.importorskip("networkx")
	out = tmp_path / "a.graphml"
	assert run(["convert", example("labeled-path"), str(out)]).status == 0
	back = tmp_path / "back.itgm"
	assert run(["convert", str(out), str(back)]).status == 0
	original = read_dataset(example("labeled-path"))
	assert is_isomorphic(read_dataset(back)[0], original[0])


@given(graphs(max_vertices=5, max_edges=5))
def test_itgm_round_trip_property(g):
	with tempfile.TemporaryDirectory() as tmp:
		src, dst = Path(tmp) / "g.itgm", Path(tmp) / "h.itgm"
		write_dataset(g, src)
		assert run([str(src), str(dst)], main=convert.main).status == 0
		assert read_dataset(dst)[0] == g

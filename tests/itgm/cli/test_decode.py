"""Tests for src/itgm/cli/decode.py."""

import io
import tempfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import Dataset
from itgm.cli.options import type_flags
from itgm.codes import is_isomorphic
from itgm.io import read_dataset, read_graph, read_label_maps, write_dataset
from tests.docs.test_docs import documented_codewords
from tests.itgm.cli.run import EXAMPLES, doc_example, example, run
from tests.strategies import graphs


def _settings(name, path=None):
	"""The decode options for an example: its type flags and alphabets."""
	path = path or example(name)
	info = dict(line.split(None, 1) for line in run(["info", path]).out.splitlines())
	flags = [] if info["type"].startswith("simple") else info["type"].split()
	return [*flags, "--alphabets", info["alphabets"]]


@pytest.mark.parametrize(("name", "bits", "n"), documented_codewords())
def test_documented_codewords_decode(name, bits, n):
	r = run(["decode", bits, *_settings(name, doc_example(name))])
	assert r.status == 0
	decoded = read_graph(io.StringIO(r.out))
	assert is_isomorphic(decoded, read_graph(doc_example(name)))


def test_path_output():
	r = run(["decode", "0110001100011000110110010", "--alphabets", "0,0,0"])
	assert r.out == ("itgm graph 1\nalphabets 0 0 0\ngraph 4\nu 0 2\nu 1 3\nu 2 3\n")


def test_stdin_and_input_file(tmp_path):
	words = "# two paths\n01100 01100 01100 0110110010\n\n0110001100011000110110010\n"
	r = run(["decode", "--alphabets", "0,0,0"], stdin=words)
	assert r.status == 0
	assert r.out.startswith("itgm dataset 1\n")
	assert r.out.count("graph 4") == 2
	f = tmp_path / "words.txt"
	f.write_text(words, encoding="utf-8")
	assert run(["decode", "--input", str(f), "--alphabets", "0,0,0"]).out == r.out


def test_output_file_and_labels(tmp_path):
	out = tmp_path / "out.itgm"
	bits = run(["encode", example("labeled-mixed")]).out
	labels = EXAMPLES / "labeled-mixed.labels"
	argv = [
		"decode",
		bits.strip(),
		*_settings("labeled-mixed"),
		"--labels",
		str(labels),
	]
	assert run([*argv, "-o", str(out)]).status == 0
	assert read_label_maps(tmp_path / "out.labels") == read_label_maps(labels)
	g = read_dataset(out, tmp_path / "out.labels")
	assert is_isomorphic(g[0], read_graph(example("labeled-mixed")))
	r = run([*argv, "-o", str(tmp_path / "out.g")])
	assert r.status == 0
	assert "v 1 A" in (tmp_path / "out.g").read_text(encoding="utf-8")


@pytest.mark.parametrize(
	("argv", "message"),
	[
		(["01x1"], "only 0s and 1s"),
		(["0101"], "codeword ends"),
		(["01100011000110001101100100"], ""),
		([], "no codewords"),
	],
)
def test_bad_codewords(argv, message):
	r = run(["decode", *argv, "--alphabets", "0,0,0"])
	assert r.status == 1
	assert r.err.startswith("itgm decode: error: ")
	assert message in r.err


def test_bad_codeword_in_a_list_is_numbered():
	r = run(["decode", "0110001100011000110110010", "0101", "--alphabets", "0,0,0"])
	assert "codeword 1: " in r.err


def test_arguments_and_input_together():
	r = run(["decode", "1", "--input", "-", "--alphabets", "0,0,0"])
	assert r.status == 1


def test_alphabets_are_required():
	assert run(["decode", "1"]).status == 2


SETTINGS = st.sampled_from(
	[
		[],
		["--integer-code", "gamma", "--count-code", "k+1"],
		["--integer-code", "omega", "--count-code", "k"],
	]
)


@given(graphs(max_vertices=5, max_edges=5), SETTINGS, st.booleans())
def test_encode_then_decode_property(g, settings, lexmin):
	with tempfile.TemporaryDirectory() as tmp:
		path = Path(tmp) / "g.itgm"
		write_dataset(g, path)
		canonical = ["--canonical", "lexmin" if lexmin else "refined"]
		bits = run(["encode", str(path), *settings, *canonical]).out.strip()
		a = g.alphabets
		decode = [
			"decode",
			bits,
			*type_flags(Dataset(g).minimal_type()),
			"--alphabets",
			f"{a.vertex},{a.undirected},{a.directed}",
			*settings,
		]
		r = run(decode)
		assert r.status == 0, r.err
		assert is_isomorphic(read_graph(io.StringIO(r.out)), g)

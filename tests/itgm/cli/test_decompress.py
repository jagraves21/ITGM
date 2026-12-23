"""Tests for src/itgm/cli/decompress.py (round trips are in test_compress.py)."""

import io

from itgm.codes import is_isomorphic
from itgm.io import read_dataset, read_graph
from tests.itgm.cli.run import DOC_EXAMPLES, doc_example, run
from tests.itgm.cli.test_decode import _settings

DATA, PATTERN = doc_example("compression-data"), doc_example("compression-pattern")
LABELS = str(DOC_EXAMPLES / "compression-data" / "compression-data.labels")
FLAGS = _settings("", DATA)


def word():
	return run(["compress", DATA, PATTERN]).out.strip()


def fails(*argv, **kwargs):
	r = run(["decompress", *argv], **kwargs)
	assert (r.status, r.out) == (1, "")
	return r.err


def test_example():
	r = run(["decompress", word(), "--pattern", PATTERN, *FLAGS])
	assert (r.status, r.err) == (0, "")
	assert is_isomorphic(read_graph(io.StringIO(r.out)), read_graph(DATA))


def test_several_codewords_from_standard_input_and_label_names(tmp_path):
	out = tmp_path / "back.itgm"
	argv = ["--pattern", PATTERN, *FLAGS, "--labels", LABELS, "-o", str(out)]
	r = run(["decompress", *argv], stdin=f"{word()}\n# again\n{word()}\n")
	assert (r.status, r.out, r.err) == (0, "", "")
	data = read_dataset(out, labels=tmp_path / "back.labels")
	assert len(data) == 2
	assert data.label_maps == read_dataset(DATA, labels=LABELS).label_maps


def test_a_named_pattern_needs_the_datas_names(tmp_path):
	pattern = tmp_path / "p.g"
	run(["convert", PATTERN, str(pattern)])
	argv = [word(), "--pattern", str(pattern), *FLAGS]
	assert "give the data's names with --labels" in fails(*argv)
	r = run(["decompress", *argv, "--labels", LABELS, "-o", str(tmp_path / "b.itgm")])
	assert r.status == 0
	assert is_isomorphic(read_graph(tmp_path / "b.itgm"), read_graph(DATA))


def test_errors():
	w = word()
	assert "collapsing compression is lossy" in fails(
		w, "--pattern", PATTERN, *FLAGS, "--mode", "collapsing"
	)
	assert "cannot both be standard input" in fails("--pattern", "-", *FLAGS)
	assert "does not fit the graph type" in fails(
		w, "--pattern", PATTERN, "--alphabets", "3,1,3"
	)
	assert "outside the data's alphabet" in fails(
		w, "--pattern", PATTERN, *FLAGS[:-1], "1,1,1"
	)
	assert fails(w + "1", "--pattern", PATTERN, *FLAGS).startswith(
		"itgm decompress: error: 1 bits left"
	)
	assert "error: codeword 1: " in fails(w, w[:-1], "--pattern", PATTERN, *FLAGS)
	assert run(["decompress", w, *FLAGS]).status == 2

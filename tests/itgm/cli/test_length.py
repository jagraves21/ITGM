"""Tests for src/itgm/cli/length.py."""

import pytest

from itgm import Dataset
from itgm.io import read_dataset, write_dataset
from tests.docs.test_docs import documented_codewords
from tests.itgm.cli.run import doc_example, example, run


def test_path():
	r = run(["length", example("path")])
	assert r.status == 0
	assert r.out == "exact        25\ntheoretical  24.852\n"


@pytest.mark.parametrize(("name", "bits", "n"), documented_codewords())
def test_exact_matches_the_documented_codewords(name, bits, n):
	assert run(["length", doc_example(name), "--exact"]).out == f"{n}\n"


def test_theoretical_and_precision():
	r = run(["length", example("path"), "--theoretical", "--precision", "6"])
	assert r.out == "24.851749\n"
	assert run(
		["length", example("path"), "--theoretical", "--precision", "0"]
	).out == ("25\n")


def test_bad_precision_and_exclusive_options():
	assert run(["length", example("path"), "--precision", "-1"]).status == 2
	assert run(["length", example("path"), "--exact", "--theoretical"]).status == 2


@pytest.mark.parametrize("integer", ["delta", "gamma", "omega"])
@pytest.mark.parametrize("count", ["k-n+1", "k", "k+1"])
def test_exact_length_equals_the_codeword_length(integer, count):
	for name in ("mixed", "multi-labeled-path", "hypergraph"):
		settings = ["--integer-code", integer, "--count-code", count]
		bits = run(["encode", example(name), *settings]).out.strip()
		assert run(["length", example(name), "--exact", *settings]).out == (
			f"{len(bits)}\n"
		)


def test_dataset_table(tmp_path):
	g = read_dataset(example("path"))[0]
	path = tmp_path / "d.itgm"
	write_dataset(Dataset([g, g]), path)
	assert run(["length", str(path)]).out == (
		"graph  exact  theoretical\n0      25     24.852\n1      25     24.852\n"
	)
	assert run(["length", str(path), "--graph", "1"]).out == (
		"exact        25\ntheoretical  24.852\n"
	)

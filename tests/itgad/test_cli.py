"""Tests for itgad.cli. The output is checked with the shared vectors
(tests/vectors/itgad/cli.json), in the C++ tests, and with the guide's examples."""

import subprocess
import sys

import pytest

import itgm
from itgad.cli import main
from itgm.mining import mine
from tests.itgm.cli.run import doc_example
from tests.itgm.cli.run import run as run_tool


def run(*argv: str, stdin: str = ""):
	return run_tool(argv, stdin, main)


@pytest.fixture
def orders(tmp_path) -> str:
	folder = str(tmp_path / "orders")
	mine(itgm.io.read_dataset(doc_example("orders")), output=folder)
	return folder


def test_two_steps(orders):
	r = run(orders)
	assert (r.status, r.err) == (0, "")
	assert "vertex 16 is 6, not 3" in r.out  # the names were not read
	assert "changed and missing parts (2 of 2)" in r.out
	assert "extra parts (3 of 3)" in r.out


def test_kinds_and_scores(orders):
	assert "extra parts" not in run(orders, "--kind", "changed").out
	assert "missing parts" not in run(orders, "--kind", "extra").out
	assert "anomalies (4 of 5)" in run(orders, "--score", "bits", "--top", "4").out
	costs = ("--cost", "missing-edge=.25", "--cost", "missing-vertex=.25")
	lines = run(orders, "--kind", "missing", *costs).out.splitlines()
	assert lines[-1].startswith("0.5    missing")


@pytest.mark.parametrize(
	"value", ["edge=1", "missing-edge", "missing-edge=0", "missing-edge=x", "=1"]
)
def test_a_bad_cost(orders, value):
	r = run(orders, "--cost", value)
	assert r.status == 2
	assert "argument --cost" in r.err


def test_help_says_whose_method_it_is():
	r = run("--help")
	assert r.status == 0
	assert "William Eberle and Lawrence\nHolder" in r.out


def test_a_folder_without_an_edge(tmp_path):
	data = itgm.Graph(3, [], [{0}, {0}, {0}])
	folder = str(tmp_path / "run")
	mine(data, output=folder, min_instances=2)
	r = run(folder)
	assert (r.status, r.out) == (1, "")
	assert r.err == "itgad: error: the folder has no pattern with an edge\n"


def test_as_a_module():
	done = subprocess.run(
		[sys.executable, "-m", "itgad.cli", "--version"],
		capture_output=True,
		text=True,
		check=True,
	)
	assert done.stdout == f"itgad {itgm.__version__}\n"

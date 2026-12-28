"""Tests for src/itgm/cli/instances.py."""

import io

from itgm.compression import find_instances
from itgm.io import read_graph, read_instances
from tests.itgm.cli.run import doc_example, example, run

DATA, PATTERN = doc_example("compression-data"), doc_example("compression-pattern")


def test_example():
	r = run(["instances", DATA, PATTERN])
	assert (r.status, r.err) == (0, "")
	assert r.out == (
		"itgm instances 1\ni 0 1 2 3 : 1 2 3 4\ni 4 5 2 3 : 6 5 7 4\n"
		"i 7 8 9 10 : 10 11 12 13\n"
	)
	data, pattern = read_graph(DATA), read_graph(PATTERN)
	assert read_instances(io.StringIO(r.out), data, pattern) == find_instances(
		data, pattern
	)


def test_limit():
	r = run(["instances", DATA, PATTERN, "--max-instances", "2"])
	assert (r.status, r.out) == (1, "")
	assert r.err == (
		"itgm instances: error: the pattern has more than 2 instances; "
		"raise --max-instances\n"
	)


def test_a_pattern_that_does_not_occur():
	r = run(["instances", example("path"), doc_example("graph")])
	assert (r.status, r.out) == (0, "itgm instances 1\n")


def test_a_collection():
	r = run(["instances", example("collection/rings"), example("collection/ring")])
	assert (r.status, r.err) == (0, "")
	assert r.out == (
		"itgm instances 1\n"
		"graph 0\ni 0 1 2 3 4 : 0 1 2 3 4\n"
		"graph 2\ni 0 1 2 3 4 : 0 1 2 3 4\n"
	)

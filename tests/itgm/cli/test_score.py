"""Tests for src/itgm/cli/score.py."""

import pytest

from itgm import Dataset, Graph, UndirectedEdge
from itgm.io import read_dataset, write_dataset
from tests.itgm.cli.run import doc_example, example, run

DATA, PATTERN = doc_example("compression-data"), doc_example("compression-pattern")


def score(*argv, **kwargs):
	r = run(["score", *argv], **kwargs)
	assert (r.status, r.err) == (0, "")
	return r.out


def fails(*argv, **kwargs):
	r = run(["score", *argv], **kwargs)
	assert (r.status, r.out) == (1, "")
	return r.err


def test_example():
	assert score(DATA, PATTERN) == (
		"instances  2 of 3 (best set)\nL(H)       51\nL(D|H)     83\n"
		"total      134\nL(D)       201\nratio      0.667\n"
	)


def test_every_mode():
	assert score(DATA, PATTERN, "--mode", "all") == (
		"mode            instances  L(H)  L(D|H)  total  L(D)  ratio\n"
		"collapsing      2 of 3     51    57      108    201   0.537\n"
		"non-collapsing  2 of 3     51    72      123    201   0.612\n"
		"lossless        2 of 3     51    83      134    201   0.667\n"
		"lossless-ports  2 of 3     51    114     165    201   0.821\n"
	)


def test_theoretical():
	out = score(DATA, PATTERN, "--theoretical", "--precision", "2")
	assert out.splitlines()[1:] == [
		"L(H)       47.34",
		"L(D|H)     79.39",
		"total      126.73",
		"L(D)       190.51",
		"ratio      0.665",
	]


@pytest.mark.parametrize(
	"flags",
	[
		[],
		["--general"],
		["--hyper", "--loops", "--integer-code", "gamma", "--count-code", "k"],
		["--alphabets", "5,4,9"],
	],
)
def test_the_uncompressed_and_pattern_lengths_are_those_of_length(flags):
	out = dict(
		line.split(None, 1) for line in score(DATA, PATTERN, *flags).splitlines()
	)
	assert run(["length", DATA, "--exact", *flags]).out == f"{out['L(D)']}\n"
	# The pattern is sent with the data's code.
	if "--alphabets" in flags or "--general" in flags:
		code = [*flags, "--mixed", "--undirected-labels", "single"]
		if "--alphabets" not in flags:
			code += ["--alphabets", "3,1,3"]
		assert run(["length", PATTERN, "--exact", *code]).out == f"{out['L(H)']}\n"


def test_several_patterns(tmp_path):
	data = read_dataset(DATA)
	pattern = read_dataset(PATTERN)[0]
	single = Graph(1, vertex_labels=[0], alphabets=pattern.alphabets)
	path = tmp_path / "patterns.itgm"
	write_dataset(Dataset([pattern, single], data.label_maps), path)
	lines = score(DATA, str(path)).splitlines()
	assert lines[0].split()[:2] == ["pattern", "instances"]
	assert lines[1].split() == "0 2 of 3 51 83 134 201 0.667".split()
	assert lines[2].split()[0] == "1" and len(lines) == 3
	assert len(score(DATA, str(path), "--mode", "all").splitlines()) == 9
	assert score(DATA, str(path), "--pattern-graph", "0") == score(DATA, PATTERN)
	assert "--pattern-graph 2 is out of range" in fails(
		DATA, str(path), "--pattern-graph", "2"
	)
	for option in ("--save-instances", "--instances"):
		assert "the pattern file has 2 graphs" in fails(DATA, str(path), option, "x")


def test_a_bad_pattern_among_several_is_named(tmp_path):
	path = tmp_path / "p.itgm"
	g = Graph(2, [UndirectedEdge((0, 1))])
	write_dataset(Dataset([g, Graph(1, [UndirectedEdge((0,))])]), path)
	err = fails(example("path"), str(path))
	assert err.startswith("itgm score: error: pattern 1: the pattern does not fit")


def test_instance_files(tmp_path):
	path = tmp_path / "x.instances"
	score(DATA, PATTERN, "--save-instances", str(path))
	text = "itgm instances 1\ni 0 1 2 3 : 1 2 3 4\ni 7 8 9 10 : 10 11 12 13\n"
	assert path.read_text(encoding="utf-8") == text
	out = score(DATA, PATTERN, "--instances", str(path), "--no-select")
	assert out.startswith("instances  2 of 2 (all)\n")
	assert out.splitlines()[1:] == score(DATA, PATTERN).splitlines()[1:]
	assert score(DATA, PATTERN, "--save-instances", "-").endswith(text)
	path.write_text("itgm instances 1\ni 7 8 9 10\n", encoding="utf-8")
	assert score(DATA, PATTERN, "--instances", str(path)).startswith(
		"instances  1 of 1 "
	)


def test_selection_options():
	out = score(DATA, PATTERN, "--method", "greedy", "--objective", "size")
	assert out.startswith("instances  2 of 3 (greedy)\n")
	assert "raise limit" in fails(DATA, PATTERN, "--method", "exact", "--limit", "0")
	assert "vertex 2 is used by instances 0 and 1" in fails(
		DATA, PATTERN, "--no-select"
	)
	assert "more than 2 instances; raise --max-instances" in fails(
		DATA, PATTERN, "--max-instances", "2"
	)
	assert "needs one mode" in fails(
		DATA, PATTERN, "--mode", "all", "--save-instances", "x"
	)
	assert run(["score", DATA, PATTERN, "--limit", "-1"]).status == 2


SUBDUE = "v 1 C\nv 2 H\nv 3 C\nv 4 H\nu 1 2 s\nu 3 4 s\nu 1 3 d\n"


def test_labels_are_matched_by_name(tmp_path):
	data, pattern = tmp_path / "d.g", tmp_path / "p.g"
	data.write_text(SUBDUE, encoding="utf-8")
	pattern.write_text("v 1 C\nv 2 C\nu 1 2 d\n", encoding="utf-8")
	assert score(str(data), str(pattern)).startswith("instances  1 of 1 ")
	pattern.write_text("v 1 H\nv 2 C\nu 1 2 s\n", encoding="utf-8")
	assert score(str(data), str(pattern)).startswith("instances  2 of 2 ")
	pattern.write_text("v 1 H\nv 2 N\nu 1 2 s\n", encoding="utf-8")
	assert "no vertex label named 'N' in the data" in fails(str(data), str(pattern))
	# An itgm file without names holds the numbers themselves.
	plain = tmp_path / "plain.itgm"
	plain.write_text(
		"itgm graph 1\ngraph 2\nv 0 0\nv 1 0\nu 0 1 : 1\n", encoding="utf-8"
	)
	assert score(str(data), str(plain)).startswith("instances  1 of 1 ")
	assert "vertex labels have names but the data's do not" in fails(
		str(plain), str(pattern)
	)


def test_unlabeled_parts_must_agree():
	labeled, plain = example("labeled-path"), example("path")
	assert "vertices are not labeled, but the data's are" in fails(labeled, plain)
	assert "outside the data's alphabet of size 0" in fails(plain, labeled)
	assert "vertices are labeled, but the data's are not" in fails(
		plain, labeled, "--alphabets", "2,2,0"
	)


def test_viewing_unlabeled_data_as_labeled_labels_the_pattern_too():
	plain = example("path")
	flags = ["--vertex-labels", "single", "--undirected-labels", "multi"]
	assert score(plain, plain, *flags).startswith("instances  ")


RINGS = [example("collection/rings"), example("collection/ring")]


def test_a_collection():
	assert score(*RINGS) == (
		"instances   2 of 2 (best set)\n"
		"graphs      2 of 4\n"
		"compressed  2\n"
		"L(H)        47\n"
		"L(D|H)      209\n"
		"total       256\n"
		"L(D)        299\n"
		"ratio       0.856\n"
	)
	lines = score(*RINGS, "--mode", "all").splitlines()
	assert lines[0].split()[:5] == ["mode", "instances", "graphs", "compressed", "L(H)"]
	assert len(lines) == 5
	assert score(*RINGS, "--graph", "0").startswith(
		"instances  1 of 1 (best set)\nL(H)"
	)
	assert "more than 1 instances; raise --max-instances" in fails(
		*RINGS, "--max-instances", "1"
	)


def test_instance_files_of_a_collection(tmp_path):
	path = tmp_path / "x.instances"
	out = score(*RINGS, "--save-instances", str(path))
	assert path.read_text(encoding="utf-8") == (
		"itgm instances 1\n"
		"graph 0\ni 0 1 2 3 4 : 0 1 2 3 4\n"
		"graph 2\ni 0 1 2 3 4 : 0 1 2 3 4\n"
	)
	again = score(*RINGS, "--instances", str(path), "--no-select")
	assert again == out.replace("best set", "all")
	assert "in a collection, not one graph" in fails(
		*RINGS, "--graph", "0", "--instances", str(path)
	)


def test_a_collection_with_labels_in_some_graphs_only(tmp_path):
	a, b = Graph(1, (), [0]), Graph(1, alphabets=Graph(1, (), [0]).alphabets)
	write_dataset(Dataset([a, b]), tmp_path / "x.itgm")
	assert "no graph type fits both" in fails(
		str(tmp_path / "x.itgm"), example("collection/ring")
	)


def test_picking_one_graph(tmp_path):
	g = read_dataset(example("path"))[0]
	path = tmp_path / "two.itgm"
	write_dataset(Dataset([g, g]), path)
	assert score(str(path), example("path"), "--graph", "1") == score(
		example("path"), example("path")
	)


def test_standard_input():
	with open(PATTERN, encoding="utf-8") as f:
		assert score(DATA, "-", stdin=f.read()) == score(DATA, PATTERN)
	assert "only one of DATA and PATTERN" in fails("-", "-")

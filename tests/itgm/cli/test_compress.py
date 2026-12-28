"""Tests for src/itgm/cli/compress.py and decompress.py working together."""

import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, Dataset, Graph, GraphType, UndirectedEdge
from itgm.codes import is_isomorphic
from itgm.io import read_dataset, read_graph, write_dataset, write_graph
from tests.itgm.cli.run import doc_example, example, run
from tests.itgm.cli.test_decode import _settings
from tests.strategies import collection_cases, compression_cases

DATA, PATTERN = doc_example("compression-data"), doc_example("compression-pattern")
MODES = ["collapsing", "non-collapsing", "lossless", "lossless-ports"]
CODES = [
	[],
	["--integer-code", "gamma", "--count-code", "k"],
	["--integer-code", "omega", "--count-code", "k+1"],
]


def test_example():
	r = run(["compress", DATA, PATTERN])
	assert (r.status, r.err) == (0, "")
	assert len(r.out.strip()) == 83


@settings(max_examples=60, deadline=None)
@given(
	compression_cases(max_instances=2, max_extra_edges=4),
	st.sampled_from(MODES),
	st.sampled_from(CODES),
	st.sampled_from([[], ["--general"], ["--hyper", "--loops", "--multi"]]),
)
def test_round_trip(case, mode, code, view):
	"""The codeword has the length score prints, and decompress undoes it."""
	data, pattern, _ = case
	with tempfile.TemporaryDirectory() as folder:
		d, h = str(Path(folder) / "d.itgm"), str(Path(folder) / "h.itgm")
		write_graph(data, d)
		write_graph(pattern, h)
		how = ["--mode", mode, *code]
		r = run(["compress", d, h, *how, *view])
		assert (r.status, r.err) == (0, "")
		word = r.out.strip()
		out = run(["score", d, h, *how, *view]).out
		assert out.splitlines()[2].split() == ["L(D|H)", str(len(word))]
		if not mode.startswith("lossless"):
			return
		# View the data as the type first, so that info prints its alphabets.
		flags = _settings("", d)
		if view == ["--general"]:
			sizes = [max(1, int(x)) for x in flags[-1].split(",")]
			flags = ["--general", "--alphabets", ",".join(map(str, sizes))]
		r = run(["decompress", word, "--pattern", h, *how, *flags, *view])
		assert (r.status, r.err) == (0, "")
		back = str(Path(folder) / "back.itgm")
		Path(back).write_text(r.out, encoding="utf-8")
		t = GraphType.general() if view == ["--general"] else data.minimal_type()
		assert is_isomorphic(read_graph(back), data.as_type(t))


@pytest.mark.parametrize("mode", MODES)
def test_save_graph(tmp_path, mode):
	path = tmp_path / "c.itgm"
	used = tmp_path / "c.instances"
	argv = [DATA, PATTERN, "--mode", mode, "--save-graph", str(path)]
	r = run(["compress", *argv, "--save-instances", str(used)])
	assert r.status == 0
	saved = read_dataset(path, labels=tmp_path / "c.labels")
	assert saved.label_maps.vertex.names[:4] == ("α", "β", "γ", "Λ")
	assert sum(labels == {3} for labels in saved[0].vertex_labels) == 2
	assert used.read_text(encoding="utf-8").count("\ni ") == 2
	if not mode.startswith("lossless") or mode == "lossless":
		name = "collapsing" if mode == "collapsing" else "non-collapsing"
		want = read_dataset(doc_example(f"compression-{name}"))[0]
		assert is_isomorphic(saved[0], want)


def test_save_graph_in_another_format(tmp_path):
	path = tmp_path / "c.g"
	run(["compress", DATA, PATTERN, "--mode", "collapsing", "--save-graph", str(path)])
	assert "v 4 Λ\n" in path.read_text(encoding="utf-8")


def test_canonical_form():
	r = run(["compress", DATA, PATTERN, "--canonical", "lexmin"])
	assert r.status == 0 and len(r.out.strip()) == 83


def test_errors(tmp_path):
	r = run(["compress", DATA, PATTERN, "--save-graph", "-"])
	assert (r.status, r.out) == (1, "")
	assert "standard output holds the codeword" in r.err
	r = run(["compress", DATA, PATTERN, "--save-graph", "x.unknown"])
	assert (r.status, r.out) == (1, "")
	assert run(["compress", DATA, PATTERN, "--mode", "all"]).status == 2


RINGS = [example("collection/rings"), example("collection/ring")]


@settings(max_examples=60, deadline=None)
@given(collection_cases(), st.sampled_from(MODES), st.booleans())
def test_collection_round_trip(case, mode, general):
	graphs, pattern, _ = case
	view = ["--general"] if general else []
	with tempfile.TemporaryDirectory() as folder:
		d, h = str(Path(folder) / "d.itgm"), str(Path(folder) / "h.itgm")
		write_dataset(Dataset(graphs), d)
		write_graph(pattern, h)
		r = run(["compress", d, h, "--mode", mode, *view])
		assert (r.status, r.err) == (0, "")
		word = r.out.strip()
		out = run(["score", d, h, "--mode", mode, *view]).out
		assert f"L(D|H)      {len(word)}\n" in out or len(graphs) == 1
		if not mode.startswith("lossless"):
			return
		flags = _settings("", d)
		if general:
			sizes = [max(1, int(x)) for x in flags[-1].split(",")]
			flags = ["--general", "--alphabets", ",".join(map(str, sizes))]
		argv = [word, "--pattern", h, "--mode", mode, *flags]
		r = run(["decompress", *argv, "--graphs", str(len(graphs))])
		assert (r.status, r.err) == (0, "")
		back = Path(folder) / "back.itgm"
		back.write_text(r.out, encoding="utf-8")
		t = GraphType.general() if general else Dataset(graphs).minimal_type()
		for a, b in zip(read_dataset(back), graphs, strict=True):
			assert is_isomorphic(a, b.as_type(t))


def test_save_the_graphs_of_a_collection(tmp_path):
	path = tmp_path / "c.itgm"
	used = tmp_path / "c.instances"
	argv = [*RINGS, "--save-graph", str(path), "--save-instances", str(used)]
	assert run(["compress", *argv]).status == 0
	saved = read_dataset(path)
	assert [g.num_vertices for g in saved] == [4, 8, 3, 6]
	assert [sum(x == {4} for x in g.vertex_labels) for g in saved] == [1, 0, 1, 0]
	assert used.read_text(encoding="utf-8").count("\ngraph ") == 2


def test_graphs_with_different_port_labels_cannot_be_saved_together(tmp_path):
	a = Alphabets(2, 1, 0)
	edge = [UndirectedEdge((0, 1), 0)]
	data = [Graph(2, edge, [{0, 1}, {0}], a), Graph(2, edge, [{0}, {0}], a)]
	write_dataset(Dataset(data), tmp_path / "d.itgm")
	write_graph(Graph(2, edge, [0, 0], a), tmp_path / "h.itgm")
	argv = [str(tmp_path / "d.itgm"), str(tmp_path / "h.itgm")]
	argv += ["--save-graph", str(tmp_path / "c.itgm")]
	assert run(["compress", *argv]).status == 0
	r = run(["compress", *argv, "--mode", "lossless-ports"])
	assert (r.status, r.out) == (1, "")
	assert "need different port labels" in r.err

"""Tests for src/itgm/mining/saved.py and what result.py reads from it."""

import shutil
from collections import namedtuple

import pytest

from itgm import Dataset, Graph, LabelMap, LabelMaps
from itgm.errors import FormatError, MiningError
from itgm.io import read_dataset, read_instances
from itgm.mining import (
	Miner,
	check_run,
	combine_run,
	mine,
	open_run,
)
from tests.itgm.mining.test_disk import DATA, contents

pytestmark = pytest.mark.usefixtures("each_backend")

NAMES = LabelMaps(vertex=LabelMap(["red", "blue"]))
EVERYTHING = {
	"max_size": 3,
	"save_instances": "all",
	"extension_graph": True,
	"min_instances": 1,
}


@pytest.fixture
def full(tmp_path):
	"""A run that saved everything."""
	mine(Dataset(DATA, NAMES), output=tmp_path / "run", **EVERYTHING)
	return tmp_path / "run"


def test_the_files_of_a_run(tmp_path):
	common = {"data.itgm", "patterns.itgm", "patterns.bin", "run.txt"}
	sizes = {f"size-{i:04d}.instances.bin" for i in range(4)}
	for save, chosen in (("none", set()), ("chosen", {"chosen.instances.bin"})):
		mine(DATA, max_size=3, save_instances=save, output=tmp_path / save)
		assert contents(tmp_path / save).keys() == common | chosen
	mine(Dataset(DATA, NAMES), output=tmp_path / "all", **EVERYTHING)
	expected = common | sizes | chosen
	expected |= {"data.labels", "children.bin", "parents.bin"}
	assert contents(tmp_path / "all").keys() == expected


def test_reading_a_run(full):
	result = mine(Dataset(DATA, NAMES), **EVERYTHING)
	graph = result.extension_graph
	with open_run(full) as run:
		assert run.data == DATA
		assert run.label_maps == NAMES
		assert run.complete
		assert run.stopped == "it reached max_size 3"
		assert (run.uncompressed, run.sizes) == (result.uncompressed, result.sizes)
		assert len(run) == len(graph.patterns) == sum(x.patterns for x in run.sizes)
		assert [p.id for p in run.top] == [p.id for p in result.patterns]
		for p, q in zip(run.patterns(), graph.patterns, strict=True):
			assert (p.graph, p.mdl, p.bits_saved) == (q.graph, q.mdl, q.bits_saved)
			assert p.instances is None
			assert tuple(run.chosen(p.id)) == q.instances
			assert len(run.instances(p.id)) == p.num_instances
			assert run.parents(p.id) == graph.parents(p.id)
			assert run.children(p.id) == graph.children(p.id)
		with pytest.raises(MiningError, match="has no pattern 9999"):
			run.pattern(9999)
	patterns = read_dataset(full / "patterns.itgm")
	assert list(patterns) == [p.graph for p in graph.patterns]


def test_the_extension_graph_has_every_step():
	"""A pattern's parents are the connected patterns with one edge less."""
	from itgm.codes import canonical_graph
	from tests.itgm.mining.helpers import subgraph

	graph = mine(DATA, **EVERYTHING).extension_graph
	ids = {canonical_graph(p.graph): p.id for p in graph.patterns}
	assert graph.links
	for p in graph.patterns:
		expected = set()
		if p.size > 1:
			g = p.graph
			for k in range(len(g.edges)):
				rest = [e for i, e in enumerate(g.edges) if i != k]
				form = canonical_graph(
					subgraph(g.num_vertices, rest, g.vertex_labels, g.alphabets)
				)
				if form in ids:  # otherwise it falls apart
					expected.add(ids[form])
		assert graph.parents(p.id) == sorted(expected)
	assert {(p, c) for p, c in graph.links} == {
		(p.id, c) for p in graph.patterns for c in graph.children(p.id)
	}


def test_what_was_not_saved(tmp_path):
	result = mine(DATA, max_size=2, output=tmp_path / "a", save_instances="none")
	best = result.patterns[0].id
	with open_run(tmp_path / "a") as run:
		for ask, message in (
			(run.chosen, "chosen instances of pattern .* were not saved"),
			(run.instances, "did not save the instances"),
			(run.parents, "did not save the extension graph"),
		):
			with pytest.raises(MiningError, match=message):
				ask(best)
	mine(DATA, max_size=2, output=tmp_path / "b")
	with open_run(tmp_path / "b") as run:
		with pytest.raises(MiningError, match="only the chosen ones"):
			run.instances(best)
	with pytest.raises(MiningError, match="did not keep every instance"):
		result.instances(best)
	with pytest.raises(MiningError, match="no pattern 9999"):
		mine(DATA, max_size=1, save_instances="all").instances(9999)
	with pytest.raises(MiningError, match="already saved"):
		result.save(tmp_path / "c")


def test_combining(full, tmp_path):
	with open_run(full) as run:
		before = {p.id: list(run.instances(p.id)) for p in run.patterns()}
	assert combine_run(full)
	names = contents(full)
	assert "all.instances.bin" in names
	assert not any(name.startswith("size-") for name in names)
	with open_run(full) as run:
		assert before == {p.id: list(run.instances(p.id)) for p in run.patterns()}
	assert check_run(full) == []
	assert not combine_run(full)
	mine(Dataset(DATA, NAMES), output=tmp_path / "b", combine=True, **EVERYTHING)
	combined = contents(tmp_path / "b")
	assert combined["all.instances.bin"] == names["all.instances.bin"]


def test_combining_needs_room_and_a_finished_run(full, tmp_path, monkeypatch):
	Miner(DATA, output=tmp_path / "b").step()
	with pytest.raises(MiningError, match="has not finished"):
		combine_run(tmp_path / "b")
	before = contents(full)
	usage = namedtuple("Usage", "total used free")(0, 0, 10)
	monkeypatch.setattr(shutil, "disk_usage", lambda path: usage)
	with pytest.raises(MiningError, match="only 10 are free"):
		combine_run(full)
	assert contents(full) == before


def test_exporting(full, tmp_path):
	with open_run(full) as run:
		p = run.top[0]
		files = run.export(p.id, tmp_path / "best.one")
		assert [f.name for f in files] == [
			"best.one.itgm",
			"best.one.instances",
			"best.one.labels",
		]
		exported = read_dataset(files[0], labels=files[2])
		assert exported[0] == p.graph
		assert exported.label_maps == NAMES
		found = read_instances(files[1], run.data, p.graph)
		assert found == list(run.instances(p.id))
		run.export(p.id, tmp_path / "best.one", every=False)
		found = read_instances(files[1], run.data, p.graph)
		assert found == list(run.chosen(p.id))


def swap(path, old, new):
	data = path.read_bytes()
	assert old.encode() in data
	path.write_bytes(data.replace(old.encode(), new.encode(), 1))


def test_checking_finds_damage(full, tmp_path):
	def copy(name):
		return shutil.copytree(full, tmp_path / name)

	other = copy("other")
	swap(other / "data.itgm", "u 6 7", "u 5 7")
	assert any("changed after the run" in x for x in check_run(other))

	flipped = copy("flipped")
	path = flipped / "size-0002.instances.bin"
	data = bytearray(path.read_bytes())
	data[41] ^= 255
	path.write_bytes(data)
	(problem,) = check_run(flipped)
	assert "do not match their checksum" in problem

	missing = copy("missing")
	(missing / "size-0001.instances.bin").unlink()
	(missing / "parents.bin").unlink()
	assert len(check_run(missing)) == 2

	mixed = copy("mixed")
	mine(DATA, output=tmp_path / "b", **{**EVERYTHING, "top_k": 3})
	shutil.copy(tmp_path / "b" / "chosen.instances.bin", mixed)
	(problem,) = check_run(mixed)
	assert "belongs to another run" in problem

	broken = copy("broken")
	swap(broken / "patterns.itgm", "u 0 1", "u 0 9")
	assert any("is damaged at pattern" in x for x in check_run(broken))


def test_damaged_text_files(full):
	path = full / "run.txt"
	data = path.read_bytes()
	for old, new, message in (
		("itgm run 1", "itgm run 2", "has format version 2"),
		("itgm run 1", "hello", "is not an ITGM run file"),
		("number ", "numero ", "is damaged"),
		("state finished", "", "is damaged"),
		("top-k 10", "top-k ten", "a setting is wrong"),
	):
		swap(path, old, new)
		with pytest.raises(FormatError, match=message):
			open_run(full)
		path.write_bytes(data)
	with pytest.raises(MiningError, match="holds no saved run"):
		open_run(full / "nothing")


def test_a_run_without_patterns(tmp_path):
	result = mine(Graph(3), output=tmp_path / "run")
	assert result.patterns == ()
	assert check_run(tmp_path / "run") == []
	with open_run(tmp_path / "run") as run:
		assert run.top == ()
		assert len(run) == 0
		assert run.result() == result


def test_the_data_must_be_one_graph():
	with pytest.raises(MiningError, match="Dataset with one graph"):
		mine(Dataset([DATA, DATA]))
	assert mine(Dataset([DATA]), max_size=1) == mine(DATA, max_size=1)

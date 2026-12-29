"""Tests for src/itgm/cli/results.py."""

from pathlib import Path

import pytest

from itgm.io import read_dataset, read_instances
from itgm.mining import Miner, mine, open_run
from tests.itgm.cli.run import doc_example, run

DATA = doc_example("compression-data")


@pytest.fixture(scope="module")
def full(tmp_path_factory):
	folder = tmp_path_factory.mktemp("results") / "full"
	mine(
		read_dataset(DATA),
		max_size=4,
		save_instances="all",
		extension_graph=True,
		output=folder,
	)
	return folder


def ok(*argv):
	r = run(["results", *map(str, argv)])
	assert (r.status, r.err) == (0, "")
	return r.out


def fails(*argv):
	r = run(["results", *map(str, argv)])
	assert (r.status, r.out) == (1, "")
	return r.err


def test_info(full, tmp_path):
	lines = [line.split() for line in ok("info", full).splitlines()]
	assert ["state", "finished:", "it", "reached", "max_size", "4"] in lines
	assert ["patterns", "saved", "16"] in lines
	assert ["save", "instances", "all"] in lines
	assert lines[-6:] == [
		["size", "patterns", "instances"],
		["0", "3", "11"],
		["1", "4", "11"],
		["2", "4", "12"],
		["3", "4", "14"],
		["4", "1", "3"],
	]
	Miner(read_dataset(DATA), output=tmp_path / "run").step()
	out = ok("info", tmp_path / "run")
	assert "not finished; it can be resumed" in out
	assert ok("list", tmp_path / "run").count("\n") == 4


def test_list(full):
	def ids(*options):
		return [int(x.split()[0]) for x in ok("list", full, *options).splitlines()[1:]]

	assert ids("--limit", 3) == [15, 11, 12]
	assert ids("--sort", "id") == list(range(16))
	assert ids("--sort", "size", "--limit", 4) == [0, 1, 2, 3]
	assert ids("--sort", "total") == ids("--sort", "saved")
	assert ids("--sort", "instances", "--limit", 1) == [0]


def test_show(full):
	assert ok("show", full, 15, "--limit", 2) == (
		"pattern  size  instances  L(H)  L(D|H)  total  saved\n"
		"15       4     3          51    83      134    67\n"
		"\n"
		"graph 4\nv 0 0\nv 1 1\nv 2 2\nv 3 0\n"
		"d 0 -> 1 : 0\nd 0 -> 2 : 0\nd 1 -> 3 : 1\nd 2 -> 3 : 1\n"
		"\n"
		"parents: 11 12 13 14\nchildren: none\n"
		"\n"
		"instances (2 of 3):\ni 0 1 2 3 : 1 2 3 4\ni 4 5 2 3 : 6 5 7 4\n"
	)


def test_show_what_was_saved(tmp_path):
	data = read_dataset(DATA)
	for save in ("chosen", "none"):
		mine(data, output=tmp_path / save, save_instances=save)
	assert "chosen instances (2 of 2):" in ok("show", tmp_path / "chosen", 15)
	assert "instances (" not in ok("show", tmp_path / "none", 15)
	assert "parents" not in ok("show", tmp_path / "none", 15)


def test_export(full, tmp_path, monkeypatch):
	monkeypatch.chdir(tmp_path)
	assert ok("export", full, 15) == "pattern-15.itgm\npattern-15.instances\n"
	pattern = read_dataset("pattern-15.itgm")[0]
	data = read_dataset(DATA)[0]
	assert len(read_instances("pattern-15.instances", data, pattern)) == 3
	ok("export", full, 15, "--instances", "chosen", "-o", "best")
	assert len(read_instances("best.instances", data, pattern)) == 2
	r = run(["score", DATA, "best.itgm", "--instances", "best.instances"])
	assert "total      134" in r.out


def test_combine_and_check(tmp_path):
	folder = tmp_path / "run"
	mine(read_dataset(DATA), max_size=3, save_instances="all", output=folder)
	assert ok("check", folder) == "no problems found\n"
	assert ok("combine", folder) == "combined into all.instances.bin\n"
	assert ok("combine", folder) == "nothing to combine\n"
	assert ok("check", folder) == "no problems found\n"
	(folder / "all.instances.bin").write_bytes(b"")
	(folder / "chosen.instances.bin").write_bytes(b"")
	err = fails("check", folder).splitlines()
	assert len(err) == 2
	assert all(x.startswith("itgm results: error: ") for x in err)


def test_errors(full, tmp_path):
	assert "holds no saved run" in fails("info", tmp_path)
	assert "has no pattern 99" in fails("show", full, 99)
	assert run(["results"]).status == 2


def test_importance_and_hidden_patterns(full, tmp_path):
	folder = tmp_path / "run"
	mine(
		read_dataset(DATA),
		max_size=2,
		extension_graph=True,
		output=folder,
		importance=lambda c: c.size + 0.5,
		filter=lambda c: "keep" if c.size else "hide",
	)
	head, *rows = [x.split() for x in ok("list", folder).splitlines()]
	assert head[-3:] == ["saved", "importance", "hidden"]
	assert [row[-2:] for row in rows] == [
		*[["2.5", "no"]] * 4,
		*[["1.5", "no"]] * 4,
		*[["0.5", "yes"]] * 3,
	]
	saved = [
		int(x.split()[6])
		for x in ok("list", folder, "--sort", "saved").splitlines()[1:]
	]
	assert saved == sorted(saved, reverse=True)
	assert "importance" in ok("info", folder)
	assert "no importance function" in fails("list", full, "--sort", "importance")


def test_a_collection(tmp_path):
	path = Path(__file__).parent / "examples" / "collection" / "rings.itgm"
	folder = tmp_path / "run"
	mine(read_dataset(path), save_instances="all", output=folder, min_graphs=2)
	info = ok("info", folder)
	assert "graphs             4\n" in info
	assert "min graphs         2\n" in info
	with open_run(folder) as saved:
		best = saved.top[0]
	assert ok("list", folder, "--limit", 1).splitlines()[0].split()[:4] == [
		"pattern",
		"size",
		"instances",
		"graphs",
	]
	assert ok("show", folder, best.id).endswith(
		"instances (2 of 2):\n"
		"graph 0\ni 2 1 3 0 4 : 1 2 0 3 4\n"
		"graph 2\ni 2 1 3 0 4 : 1 2 0 3 4\n"
	)
	assert ok("show", folder, best.id, "--limit", 1).endswith(
		"instances (1 of 2):\ngraph 0\ni 2 1 3 0 4 : 1 2 0 3 4\n"
	)
	ok("export", folder, best.id, "-o", tmp_path / "best")
	assert "graph 2\n" in (tmp_path / "best.instances").read_text()
	assert ok("check", folder) == "no problems found\n"

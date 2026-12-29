"""Results folders for a collection of graphs (disk.py, spilling.py and saved.py)."""

import shutil

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Dataset, _backend
from itgm.errors import FormatError, MiningError
from itgm.io import read_collection_instances, read_dataset
from itgm.mining import check_run, combine_run, mine, open_run, resume
from itgm.mining import spilling as spilling_module
from itgm.mining.binary import SUPPORTS, RecordFile
from itgm.mining.settings import BEAM, BREADTH_FIRST, ONE_AT_A_TIME, SEARCHES
from tests.conftest import load_backend
from tests.itgm.mining.helpers import cycle, mining_collections, star, undirected
from tests.itgm.mining.test_disk import Crash, Power, close_files, contents

pytestmark = pytest.mark.usefixtures("each_backend")

DATA = Dataset(
	[
		cycle(3),
		undirected(5, [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4)]),
		star(3),
		cycle(3),
	]
)

KEEP = [
	{"save_instances": "none"},
	{"save_instances": "chosen", "extension_graph": True},
	{"save_instances": "all", "combine": True},
	{"save_instances": "all", "extension_graph": True},
]


@pytest.fixture(autouse=True)
def few_in_memory(monkeypatch):
	monkeypatch.setattr(spilling_module, "MEMORY", 60)


def results(folder):
	"""The files other than ``run.txt``, which has the limits."""
	return {k: v for k, v in contents(folder).items() if k != "run.txt"}


@settings(max_examples=60, deadline=None)
@given(
	mining_collections(),
	st.sampled_from(SEARCHES),
	st.sampled_from(KEEP),
	st.integers(1, 2),
	st.integers(0, 12),
)
def test_disk_and_memory_agree(tmp_path_factory, data, search, keep, graphs, first):
	how = {"search": search, "min_graphs": graphs, "min_instances": 1, **keep}
	if search == BEAM:
		how["beam_width"] = 3
	folder = tmp_path_factory.mktemp("run")
	memory = mine(data, max_size=3, **how)
	assert mine(data, output=folder / "disk", max_size=3, **how) == memory
	memory.save(folder / "memory")
	assert contents(folder / "memory") == contents(folder / "disk")
	assert check_run(folder / "disk") == []
	assert "graphs.bin" in contents(folder / "disk")
	with open_run(folder / "disk") as run:
		if keep["save_instances"] != "none":
			assert run.result() == memory
		for p in run.patterns():
			assert p.num_graphs == run.pattern(p.id).num_graphs
			if keep["save_instances"] == "all":
				every = run.instances_by_graph(p.id)
				assert p.num_graphs == sum(map(bool, every))
				assert every == memory.instances_by_graph(p.id)

	# Stop early, and go on.
	more, parts = {"max_size": 3}, folder / "parts"
	if search in ONE_AT_A_TIME:
		less, how["max_size"] = {"max_patterns": 1 + first}, 3
		more = {"max_patterns": 1000}
	else:
		less = {"max_size": 1}
	part = mine(data, output=parts, **less, **how)
	assert check_run(parts) == []
	with open_run(parts) as run:
		if keep["save_instances"] != "none" or run.unfinished:
			assert run.result() == part
	if not part.complete:
		again = resume(parts, **more)
		assert again.patterns == memory.patterns
		assert results(parts) == results(folder / "disk")


@pytest.mark.parametrize(
	"search, keep",
	[
		(BREADTH_FIRST, KEEP[1]),
		("best-first", KEEP[3]),
		*(
			pytest.param(search, keep, marks=pytest.mark.slow)
			for search in SEARCHES
			for keep in KEEP
		),
	],
)
def test_a_run_stopped_at_any_moment_can_be_resumed(
	tmp_path, monkeypatch, search, keep
):
	monkeypatch.setattr(spilling_module, "INTERVAL", 0)  # save after each step
	monkeypatch.setattr(spilling_module, "SHARE", 0)
	how = {"min_instances": 1, "search": search, "max_size": 2, **keep}
	with monkeypatch.context() as patch:
		power = Power(patch)
		result = mine(DATA, output=tmp_path / "whole", **how)
	expected = contents(tmp_path / "whole")
	resumed = 0
	for last in range(0, power.count, 1 + power.count // 60):
		folder = tmp_path / str(last)
		with monkeypatch.context() as patch:
			Power(patch, last)
			with pytest.raises(Crash):
				mine(DATA, output=folder, **how)
		close_files()
		there = contents(folder)
		if "checkpoint.txt" not in there and "search.txt" not in there:
			continue  # it had only just started, or was done
		again = resume(folder)
		if keep["save_instances"] != "none":
			assert again == result
		assert contents(folder) == expected
		resumed += 1
		shutil.rmtree(folder)
	assert resumed > 20


@pytest.mark.parametrize("search", SEARCHES)
def test_both_backends_write_the_same_files(tmp_path, search):
	how = {
		"min_instances": 1,
		"min_graphs": 2,
		"search": search,
		"save_instances": "all",
		"extension_graph": True,
	}
	backends = [load_backend(name) for name in _backend.BACKENDS]
	before = _backend.active()
	first = {"watch": lambda s: s.stop() if (s.event, s.size) == ("size", 1) else None}
	more = {"max_size": 3}
	if search in ONE_AT_A_TIME:
		how["max_size"] = 3
		first, more = {"max_patterns": 4}, {"max_patterns": 1000}
	try:
		for i, backend in enumerate(backends):
			_backend.activate(backend)
			mine(DATA, output=tmp_path / str(i), **first, **how)
		assert contents(tmp_path / "0") == contents(tmp_path / "1")
		# Each goes on with the run of the other.
		for i, backend in enumerate(reversed(backends)):
			_backend.activate(backend)
			resume(tmp_path / str(i), **more)
		assert contents(tmp_path / "0") == contents(tmp_path / "1")
	finally:
		_backend.activate(before)


def test_what_a_folder_has(tmp_path):
	how = {"max_size": 3, "min_instances": 1, "importance": lambda c: c.size}
	result = mine(DATA, output=tmp_path / "run", save_instances="all", **how)
	with RecordFile(tmp_path / "run" / "graphs.bin", SUPPORTS) as records:
		assert list(records) == sorted((p.id, p.num_graphs) for p in result.patterns)
	run = (tmp_path / "run" / "run.txt").read_text()
	assert "min-graphs" not in run  # it is the default
	assert combine_run(tmp_path / "run")
	assert check_run(tmp_path / "run") == []
	with open_run(tmp_path / "run") as run:
		assert run.data.num_vertices == 15
		p = next(p for p in run.top if p.graph.num_vertices == 3 and p.num_graphs == 3)
		files = run.export(p.id, tmp_path / "best")
		found = read_collection_instances(files[1], DATA, p.graph)
		assert tuple(map(tuple, found)) == run.instances_by_graph(p.id)
		run.export(p.id, tmp_path / "best", every=False)
		found = read_collection_instances(files[1], DATA, p.graph)
		assert tuple(map(tuple, found)) == run.chosen_by_graph(p.id)
	assert read_dataset(tmp_path / "run" / "data.itgm") == DATA

	mine(DATA, output=tmp_path / "two", min_graphs=2, max_size=1)
	assert "min-graphs 2\n" in (tmp_path / "two" / "run.txt").read_text()
	with open_run(tmp_path / "two") as run:
		assert run.settings.min_graphs == 2


def test_the_folder_of_a_single_graph_says_nothing_about_graphs(tmp_path):
	mine(DATA[1], output=tmp_path / "run", max_size=2)
	assert "graphs.bin" not in contents(tmp_path / "run")
	assert "min-graphs" not in (tmp_path / "run" / "run.txt").read_text()


def test_damage(tmp_path):
	mine(DATA, output=tmp_path / "run", min_instances=1, max_size=3)
	path = tmp_path / "run" / "graphs.bin"
	data = bytearray(path.read_bytes())
	data[48] ^= 64
	path.write_bytes(data)
	(problem,) = check_run(tmp_path / "run")
	assert "graphs have pattern 1, which cannot be" in problem
	path.unlink()
	with (
		open_run(tmp_path / "run") as run,
		pytest.raises((OSError, FormatError, MiningError)),
	):
		list(run.patterns())

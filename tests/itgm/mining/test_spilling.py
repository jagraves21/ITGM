"""Tests for src/itgm/mining/spilling.py and src/itgm/mining/state.py."""

import os
import re
import shutil
from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import _backend
from itgm.errors import DiskError, FormatError, MiningError
from itgm.mining import Miner, check_run, combine_run, mine, open_run, resume
from itgm.mining import spilling as spilling_module
from itgm.mining.disk import Disk
from itgm.mining.settings import ONE_AT_A_TIME, SAVE_INSTANCES
from itgm.mining.spilling import SpillingStore
from tests.conftest import load_backend
from tests.itgm.mining.helpers import (
	ANY,
	complete,
	cycle,
	mining_graphs,
	multi_label_graphs,
)
from tests.itgm.mining.test_disk import DATA, Crash, Power, close_files, contents

pytestmark = pytest.mark.usefixtures("each_backend")

each_search = pytest.mark.parametrize("search", ONE_AT_A_TIME)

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


def lists(folder):
	return sorted(name for name in contents(folder) if name.startswith("lists-"))


@settings(max_examples=60, deadline=None)
@given(
	st.one_of(mining_graphs(max_edges=8, labelings=ANY), multi_label_graphs(5, 4)),
	st.sampled_from(ONE_AT_A_TIME),
	st.sampled_from(SAVE_INSTANCES),
	st.booleans(),
	st.booleans(),
	st.sampled_from([1, 3, 10]),
	st.sampled_from(["two-stage", "greedy"]),
	st.sampled_from(["canonical", "lookup"]),
	st.lists(st.integers(1, 40), max_size=4),
)
def test_disk_and_memory_agree(
	tmp_path_factory,
	data,
	search,
	save,
	graph,
	combine,
	top_k,
	selection,
	symmetries,
	stops,
):
	"""The same result, and the same files if the one in memory is saved, wherever the
	search is stopped and resumed."""
	how = {
		"min_instances": 1,
		"search": search,
		"max_size": 3,
		"save_instances": save,
		"extension_graph": graph,
		"combine": combine,
		"top_k": top_k,
		"selection": selection,
		"automorphisms": symmetries,
	}
	folder = tmp_path_factory.mktemp("run")
	memory = mine(data, **how)
	assert mine(data, output=folder / "disk", **how) == memory
	memory.save(folder / "memory")
	assert contents(folder / "memory") == contents(folder / "disk")
	assert check_run(folder / "disk") == []

	parts = folder / "parts"
	part = mine(data, output=parts, max_patterns=1, **how)
	most = 1
	for more in stops:
		assert check_run(parts) == []
		if part.complete:
			break
		with open_run(parts) as run:
			assert run.unfinished
			assert run.result() == part
			if save == "all":
				for p in run.patterns():
					assert len(run.instances(p.id)) == p.num_instances
		most += more
		part = resume(parts, max_patterns=most)
	if not part.complete:
		assert resume(parts, max_patterns=10**6) == memory
	assert results(parts) == results(folder / "disk")


@each_search
def test_theoretical_lengths_and_hooks(tmp_path, search):
	hooks = {
		"importance": lambda c: c.bits_saved / 7,
		"filter": lambda c: "hide" if c.size == 2 else c.num_instances < 9,
	}
	how = {
		"min_instances": 1,
		"theoretical": True,
		"extension_graph": True,
		"max_size": 4,
	}
	whole = mine(DATA, output=tmp_path / "whole", search=search, **how, **hooks)
	part = mine(
		DATA,
		output=tmp_path / "part",
		search=search,
		max_patterns=12,
		**how,
		**hooks,
	)
	assert not part.complete
	with open_run(tmp_path / "part") as run:
		assert run.result() == part  # to the last digit
	with pytest.raises(MiningError, match="give it again"):
		resume(tmp_path / "part", max_patterns=10**6)
	again = resume(tmp_path / "part", max_patterns=10**6, **hooks)
	assert again == whole
	assert results(tmp_path / "part") == results(tmp_path / "whole")
	assert any(p.hidden for p in again.extension_graph.patterns)


@each_search
def test_both_backends_write_the_same_files(tmp_path, search):
	how = {"min_instances": 1, "search": search, "save_instances": "all", "max_size": 3}
	backends = [load_backend(name) for name in _backend.BACKENDS]
	before = _backend.active()
	try:
		for i, backend in enumerate(backends):
			_backend.activate(backend)
			mine(DATA, output=tmp_path / str(i), max_patterns=20, **how)
		assert contents(tmp_path / "0") == contents(tmp_path / "1")
		assert lists(tmp_path / "0")
		# Each goes on with the run of the other.
		for i, backend in enumerate(reversed(backends)):
			_backend.activate(backend)
			resume(tmp_path / str(i), max_patterns=10**6)
		assert contents(tmp_path / "0") == contents(tmp_path / "1")
	finally:
		_backend.activate(before)


@pytest.mark.parametrize(
	"search, keep",
	[
		("best-first", KEEP[2]),
		("depth-first", KEEP[1]),
		("random", KEEP[3]),
		*(
			pytest.param(search, keep, marks=pytest.mark.slow)
			for search in ONE_AT_A_TIME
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
	for last in range(0, power.count, 1 + power.count // 150):
		folder = tmp_path / str(last)
		with monkeypatch.context() as patch:
			Power(patch, last)
			with pytest.raises(Crash):
				mine(DATA, output=folder, **how)
		close_files()
		there = contents(folder)
		if "checkpoint.txt" not in there and "search.txt" not in there:
			# It had only just started, or removed the checkpoint as its last act.
			if "run.txt" in there and last > power.count // 2:
				assert there == expected
			continue
		try:
			with open_run(folder) as run:
				assert run.unfinished and not run.complete
		except MiningError as exc:
			assert "resume it to finish" in str(exc)
		else:
			assert check_run(folder) == []
		again = resume(folder)
		if keep["save_instances"] != "none":
			assert again == result
		assert contents(folder) == expected
		resumed += 1
		shutil.rmtree(folder)
	assert resumed > 50


@each_search
def test_an_interrupted_run_goes_on_from_the_last_save(tmp_path, monkeypatch, search):
	how = {"min_instances": 1, "search": search, "max_size": 3}
	miner = Miner(DATA, output=tmp_path / "run", **how)
	for _ in range(6):
		miner.step()
	with open_run(tmp_path / "run") as run:
		assert run.sizes == ()  # nothing was saved yet
	monkeypatch.setattr(spilling_module, "INTERVAL", 0)
	monkeypatch.setattr(spilling_module, "SHARE", 0)
	miner.step()
	with open_run(tmp_path / "run") as run:
		assert run.state == "running"
		assert run.result().patterns == miner.result().patterns
		assert run.sizes == miner.result().sizes
	monkeypatch.undo()
	miner.step()
	miner._store.close()
	assert resume(tmp_path / "run") == mine(DATA, **how)


@each_search
def test_stopping_with_a_watch_function(tmp_path, search):
	def stop(status):
		if status.found > 3 and status.size == 2:
			status.stop("enough")

	how = {"min_instances": 1, "search": search, "max_size": 3, "extension_graph": True}
	part = mine(DATA, output=tmp_path / "run", watch=stop, **how)
	assert (part.complete, part.stopped) == (False, "enough")
	with open_run(tmp_path / "run") as run:
		assert run.result() == part
	seen = []
	again = resume(tmp_path / "run", watch=lambda status: seen.append(status.found))
	assert seen
	assert again.patterns == mine(DATA, **how).patterns


@each_search
def test_a_failed_step(tmp_path, search):
	"""The search cannot go on, but it can be resumed from the last save."""

	def fails(candidate):
		if candidate.size == 3:
			raise ZeroDivisionError
		return True

	how = {"min_instances": 1, "search": search, "max_size": 3}
	with pytest.raises(ZeroDivisionError):
		mine(DATA, output=tmp_path / "run", filter=fails, **how)
	with open_run(tmp_path / "run") as run:
		assert run.state == "running"
	assert check_run(tmp_path / "run") == []
	again = resume(tmp_path / "run", filter=lambda candidate: True)
	assert again.patterns == mine(DATA, **how).patterns


@each_search
def test_larger_limits_continue_a_run(tmp_path, search):
	data, folder = complete(7), tmp_path / "run"
	how = {
		"min_instances": 1,
		"search": search,
		"selection": "greedy",
		"save_instances": "all",
	}
	part = mine(data, output=folder, max_disk=12_000, **how)
	assert part.stopped == "the instances of the next patterns may not fit in max_disk"
	assert sum(map(len, contents(folder).values())) <= 12_000
	assert len(part.sizes) > 2
	with open_run(folder) as run:
		assert (run.state, run.stopped) == ("stopped", part.stopped)
	again = resume(folder, max_disk=10**7, max_patterns=12)
	assert again == mine(data, max_patterns=12, **how)
	assert again.stopped == "it reached max_patterns 12"


@each_search
def test_a_given_size_that_does_not_fit_is_an_error(tmp_path, search):
	data, folder = complete(7), tmp_path / "run"
	how = {"min_instances": 1, "search": search, "max_size": 4, "selection": "greedy"}
	with pytest.raises(DiskError, match="limit of 12,000 bytes after finding .* saved"):
		mine(data, output=folder, max_disk=12_000, **how)
	assert not re.search(r"\.(part|final)", " ".join(contents(folder)))
	assert check_run(folder) == []
	with open_run(folder) as run:
		assert run.state == "stopped"
		assert "disk limit" in run.stopped
	assert resume(folder, max_disk=10**7) == mine(data, **how)


def test_no_room_for_the_results(tmp_path, monkeypatch):
	real, folder = Disk.write, tmp_path / "run"

	def write(self, f, data):
		if "chosen" in str(f.name) and len(data) > 100:
			raise DiskError("the disk is full")
		real(self, f, data)

	how = {"min_instances": 1, "search": "best-first", "max_size": 3}
	with monkeypatch.context() as patch:
		patch.setattr(Disk, "write", write)
		with pytest.raises(DiskError, match="full while writing the results; the run"):
			mine(DATA, output=folder, **how)
	assert not [name for name in contents(folder) if name.endswith(".final")]
	assert check_run(folder) == []
	assert resume(folder) == mine(DATA, **how)


@pytest.mark.parametrize("failures", [1, 2, 100])
def test_the_disk_fails_while_new_files_replace_the_old(
	tmp_path, monkeypatch, failures
):
	"""They are put in place before others are written."""
	real, folder = os.replace, tmp_path / "run"
	calls = 0

	def fail(source, target):
		nonlocal calls
		if str(target).endswith("patterns.itgm"):
			calls += 1
			if 5 < calls <= 5 + failures:
				raise OSError(5, "Input/output error")
		real(source, target)

	how = {"search": "random", "max_size": 3, "extension_graph": True}
	with monkeypatch.context() as patch:
		patch.setattr(spilling_module, "INTERVAL", 0)
		patch.setattr(spilling_module, "SHARE", 0)
		patch.setattr(os, "replace", fail)
		with pytest.raises(DiskError, match="Input/output error after finding"):
			mine(DATA, output=folder, **how)
	assert (calls > 5 + failures) == (failures < 100)  # whether it saved again
	assert resume(folder) == mine(DATA, **how)


def test_lists_that_are_not_needed_are_removed(tmp_path, monkeypatch):
	"""A search with little room saves its state to make some."""
	saves = []
	real = SpillingStore.save_state

	def save_state(self, *args):
		saves.append(self._bytes)
		real(self, *args)
		assert self._bytes <= max(2 * self._needed, saves[-1])
		saves.append(self._bytes)

	monkeypatch.setattr(SpillingStore, "save_state", save_state)
	monkeypatch.setattr(spilling_module, "MEMORY", 500)
	data, how = (
		complete(8),
		{"search": "depth-first", "selection": "greedy", "min_instances": 1},
	)
	most = 60_000
	result = mine(data, output=tmp_path / "run", max_size=4, max_disk=most, **how)
	assert result == mine(data, max_size=4, **how)
	assert len(saves) >= 2
	assert min(saves[1::2]) < max(saves[::2]) / 2


def test_many_files_are_joined(tmp_path, monkeypatch):
	monkeypatch.setattr(spilling_module, "MOST_FILES", 2)
	how = {
		"min_instances": 1,
		"search": "best-first",
		"save_instances": "all",
		"extension_graph": True,
	}
	mine(DATA, output=tmp_path / "run", max_patterns=30, **how)
	assert len(lists(tmp_path / "run")) == 1
	assert lists(tmp_path / "run") > ["lists-0004"]
	assert check_run(tmp_path / "run") == []
	assert resume(tmp_path / "run", max_patterns=50) == mine(
		DATA, max_patterns=50, **how
	)


@each_search
def test_stepping_and_skipping_by_hand(tmp_path, search):
	how = {
		"min_instances": 1,
		"search": search,
		"extension_graph": True,
		"save_instances": "all",
	}
	disk, memory = Miner(DATA, output=tmp_path / "run", **how), Miner(DATA, **how)
	for miner in (disk, memory):
		for i in range(12):
			miner.skip() if i % 4 == 3 else miner.step()
	assert disk.result() == memory.result()
	assert disk.count_next() == memory.count_next()
	assert disk.next_fits()
	result = disk.finish()
	assert not result.complete
	with open_run(tmp_path / "run") as run:
		assert run.result() == result
		settings = replace(run.settings, max_patterns=10**6)
		again = Miner._resumed(run, settings, disk._hooks)
	for miner in (again, memory):
		while not miner.finished:
			miner.step()
	assert again.result() == memory.result()
	assert not again.finish().complete  # some were skipped


def test_what_cannot_be_resumed(tmp_path):
	folder, how = (
		tmp_path / "run",
		{"search": "best-first", "max_size": 3, "min_instances": 1},
	)
	mine(DATA, output=folder, max_patterns=9, **how)
	before = contents(folder)
	with pytest.raises(MiningError, match="best-first search cannot be resumed with"):
		resume(folder, max_size=4)
	with pytest.raises(MiningError, match="already holds a run that can be resumed"):
		mine(DATA, output=folder)
	with pytest.raises(MiningError, match="has not finished"):
		combine_run(folder)
	assert contents(folder) == before
	assert resume(folder, max_size=3, max_patterns=10**6).complete
	with pytest.raises(MiningError, match="is finished"):
		resume(folder)
	Miner(cycle(4), output=tmp_path / "other").step()
	with pytest.raises(MiningError, match="max_patterns"):
		resume(tmp_path / "other", max_patterns=3)


@pytest.mark.parametrize("search", ["best-first", "random"])
def test_damaged_files(tmp_path, search):
	whole = tmp_path / "whole"
	mine(DATA, output=whole, search=search, min_instances=1, max_patterns=20)
	(name, *_) = lists(whole)

	def damaged(change):
		folder = tmp_path / "run"
		shutil.rmtree(folder, ignore_errors=True)
		shutil.copytree(whole, folder)
		change(folder)
		with pytest.raises((FormatError, OSError)) as info:
			resume(folder, max_patterns=30)
		close_files()
		return str(info.value)

	def edit(file, old, new):
		def change(folder):
			data = (folder / file).read_bytes()
			assert old in data
			(folder / file).write_bytes(data.replace(old, new, 1))

		return change

	assert "checksum differs" in damaged(
		edit("search.txt", b"extended ", b"extended 1")
	)
	assert "checksum differs" in damaged(edit("search.txt", b"\nchecksum ", b"\nsum "))
	assert "checksum differs" in damaged(edit("search.itgm", b"graph 2", b"graph 3"))
	assert "is not an ITGM search file" in damaged(edit("search.txt", b"itgm", b"it"))
	damaged(lambda folder: (folder / name).unlink())
	damaged(lambda folder: (folder / "search.itgm").unlink())
	damaged(lambda folder: (folder / name).write_bytes(b""))

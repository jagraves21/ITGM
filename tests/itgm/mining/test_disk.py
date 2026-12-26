"""Tests for src/itgm/mining/disk.py."""

import gc
import os
import shutil
from collections import namedtuple
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Dataset, Graph, LabelMap, LabelMaps
from itgm.errors import DiskError, MiningError
from itgm.mining import Miner, check_run, mine, open_run, resume
from itgm.mining import disk as disk_module
from itgm.mining.disk import GB, Disk, disk_limit
from itgm.mining.duplicates import CHECKS
from itgm.mining.settings import SAVE_INSTANCES
from tests.itgm.mining.helpers import (
	ANY,
	complete,
	cycle,
	mining_graphs,
	multi_label_graphs,
	undirected,
)

pytestmark = pytest.mark.usefixtures("each_backend")

DATA = undirected(
	8,
	[(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (4, 5), (3, 5), (5, 6), (6, 7)],
	[0, 1, 0, 0, 1, 0, 1, 1],
)
KEEP = [
	{"save_instances": "none"},
	{"save_instances": "chosen", "extension_graph": True},
	{"save_instances": "all"},
	{"save_instances": "all", "combine": True, "extension_graph": True},
	{"save_instances": "all", "extension_graph": True},
	{"save_instances": "all", "search": "beam", "beam_width": 1},
]


def contents(folder):
	return {path.name: path.read_bytes() for path in Path(folder).iterdir()}


@settings(max_examples=60, deadline=None)
@given(
	st.one_of(mining_graphs(max_edges=8, labelings=ANY), multi_label_graphs(5, 4)),
	st.sampled_from(SAVE_INSTANCES),
	st.booleans(),
	st.booleans(),
	st.sampled_from(list(CHECKS)),
	st.sampled_from(["canonical", "lookup"]),
	st.sampled_from([None, None, 1, 3]),
)
def test_disk_and_memory_agree(
	tmp_path_factory, data, save, graph, combine, duplicates, automorphisms, width
):
	"""The same result, and the same files if the one in memory is saved."""
	how = {
		"max_size": 3,
		"save_instances": save,
		"extension_graph": graph,
		"combine": combine,
		"duplicates": duplicates,
		"automorphisms": automorphisms,
		"search": "breadth-first" if width is None else "beam",
		"beam_width": width,
	}
	folder = tmp_path_factory.mktemp("run")
	memory = mine(data, **how)
	disk = mine(data, output=folder / "disk", **how)
	assert memory == disk
	memory.save(folder / "memory")
	assert contents(folder / "memory") == contents(folder / "disk")
	assert check_run(folder / "disk") == []
	if save == "all":
		saved = memory.extension_graph.patterns if graph else memory.patterns
		for p in saved:
			assert list(memory.instances(p.id)) == list(disk.instances(p.id))
			assert len(memory.instances(p.id)) == p.num_instances
	with open_run(folder / "disk") as run:
		again = run.result()
	if save != "none":
		assert again == memory


def test_theoretical_lengths(tmp_path):
	how = {"theoretical": True, "extension_graph": True, "max_size": 3}
	result = mine(DATA, output=tmp_path / "run", **how)
	with open_run(tmp_path / "run") as run:
		assert run.result() == result  # to the last digit
	memory = mine(DATA, **how)
	assert [p.id for p in memory.patterns] == [p.id for p in result.patterns]
	for p, q in zip(memory.patterns, result.patterns, strict=True):
		assert p.mdl == pytest.approx(q.mdl)


class Crash(BaseException):
	"""The computer loses power."""


class Power:
	"""Counts what a run does to the disk, and fails at one of these moments and at
	every one after it."""

	def __init__(self, monkeypatch, last=None):
		self.count, self.last = 0, last
		for owner, name in (
			(Disk, "write"),
			(os, "replace"),
			(os, "fsync"),
			(os, "truncate"),
			(Path, "unlink"),
		):
			self.wrap(monkeypatch, owner, name)

	def wrap(self, monkeypatch, owner, name):
		real = getattr(owner, name)

		def action(*args, **kwargs):
			self.count += 1
			if self.last is not None and self.count > self.last:
				raise Crash
			return real(*args, **kwargs)

		monkeypatch.setattr(owner, name, action)


def close_files():
	"""Close what a crashed run left open: Windows cannot remove open files."""
	if os.name == "nt":
		gc.collect()


@pytest.mark.parametrize(
	"max_size, automorphisms, keep",
	[
		(2, "lookup", KEEP[0]),
		(2, "canonical", KEEP[1]),
		(2, "canonical", KEEP[2]),
		(2, "lookup", KEEP[3]),
		(2, "canonical", KEEP[4]),
		(3, "lookup", KEEP[5]),
		*(
			pytest.param(3, automorphisms, keep, marks=pytest.mark.slow)
			for automorphisms in ("canonical", "lookup")
			for keep in KEEP
		),
	],
)
def test_a_run_stopped_at_any_moment_can_be_resumed(
	tmp_path, monkeypatch, max_size, automorphisms, keep
):
	how = {
		"max_size": max_size,
		"automorphisms": automorphisms,
		"min_instances": 1,
		**keep,
	}
	with monkeypatch.context() as patch:
		power = Power(patch)
		result = mine(DATA, output=tmp_path / "whole", **how)
	expected = contents(tmp_path / "whole")
	resumed = 0
	for last in range(power.count):
		folder = tmp_path / str(last)
		with monkeypatch.context() as patch:
			Power(patch, last)
			with pytest.raises(Crash):
				mine(DATA, output=folder, **how)
		close_files()
		if not (folder / "checkpoint.txt").exists():
			# It had only just started, or removed the checkpoint as its last act.
			if "run.txt" in contents(folder) and last > power.count // 2:
				assert contents(folder) == expected
			continue
		try:
			with open_run(folder) as run:
				assert not run.complete
				for p in run.patterns():
					assert p.num_instances
		except MiningError as exc:
			assert "resume it to finish" in str(exc)
		else:
			assert check_run(folder) == []
		again = resume(folder)
		if keep["save_instances"] != "none":
			assert again == result
		assert contents(folder) == expected
		resumed += 1
	assert resumed > power.count * 0.8


def test_resuming_can_itself_be_stopped(tmp_path, monkeypatch):
	how = {"max_size": 3, "min_instances": 1, "save_instances": "all"}
	result = mine(DATA, output=tmp_path / "whole", **how)
	folder, last, tries = tmp_path / "run", 45, 0
	with monkeypatch.context() as patch:
		Power(patch, last)
		with pytest.raises(Crash):
			mine(DATA, output=folder, **how)
	close_files()
	while True:
		tries += 1
		with monkeypatch.context() as patch:
			Power(patch, 10 * tries)
			try:
				again = resume(folder)
				break
			except Crash:
				close_files()
	assert tries > 1
	assert again == result
	assert contents(folder) == contents(tmp_path / "whole")


def test_stepping_by_hand(tmp_path):
	folder = tmp_path / "run"
	miner = Miner(DATA, output=folder, min_instances=1, extension_graph=True)
	for size in range(3):
		miner.step()
		with open_run(folder) as run:
			assert len(run.sizes) == size + 1
			assert len(run) == sum(x.patterns for x in run.sizes)
			assert run.top == tuple(run.pattern(p.id) for p in miner.result().patterns)
			assert run.result().patterns == miner.result().patterns
			for p in run.patterns():
				if p.size == size:
					assert len(run.instances(p.id)) == p.num_instances
	assert not miner.finish().complete
	assert resume(folder, max_size=3).largest_size == 3


def test_larger_limits_continue_a_run(tmp_path):
	data = complete(7)
	folder = tmp_path / "run"
	how = {"selection": "greedy", "save_instances": "all"}
	part = mine(data, output=folder, max_disk=6000, **how)
	assert not part.complete
	assert "max_disk" in part.stopped
	assert sum(map(len, contents(folder).values())) <= 6000
	with open_run(folder) as run:
		assert (run.state, run.stopped) == ("stopped", part.stopped)
	whole = resume(folder, max_size=4, max_disk=10**6)
	assert whole.complete
	assert whole == mine(data, max_size=4, **how)
	with pytest.raises(MiningError, match="is finished"):
		resume(folder)


def test_a_given_size_that_does_not_fit_is_an_error(tmp_path):
	data, folder = complete(7), tmp_path / "run"
	with pytest.raises(DiskError, match="disk limit of 3,000 bytes while searching"):
		mine(data, output=folder, max_size=4, max_disk=3000, min_instances=1)
	assert not [name for name in contents(folder) if name.endswith(".part")]
	assert check_run(folder) == []
	with open_run(folder) as run:
		assert run.state == "stopped"
		done = len(run.sizes) - 1
	assert 0 < done < 4
	with pytest.raises(MiningError, match=f"already searched size {done}"):
		resume(folder, max_size=done - 1)
	assert resume(folder, max_disk=10**6).complete


def test_no_room_for_the_results(tmp_path):
	"""The final files are written before those of the search are removed."""
	folder = tmp_path / "run"
	with pytest.raises(DiskError, match="while writing the results; the run can be"):
		mine(DATA, output=folder, max_size=2, max_disk=2600)
	assert not [name for name in contents(folder) if name.endswith(".final")]
	assert check_run(folder) == []
	assert resume(folder, max_disk=10**6) == mine(DATA, max_size=2)


def test_a_failed_write_is_like_a_full_disk(tmp_path, monkeypatch):
	real, folder = Disk.write, tmp_path / "run"

	def write(self, f, data):
		if "size-0002" in f.name:
			raise OSError(28, "No space left on device")
		real(self, f, data)

	with monkeypatch.context() as patch:
		patch.setattr(Disk, "write", write)
		result = mine(DATA, output=folder)
	assert not result.complete
	assert "No space left on device" in result.stopped
	assert result.largest_size == 1
	assert resume(folder) == mine(DATA)


def test_combining_that_does_not_fit_keeps_the_files(tmp_path, monkeypatch):
	how = {"max_size": 3, "save_instances": "all", "extension_graph": True}
	real = Disk.write

	def write(self, f, data):
		if "all.instances" in f.name and f.tell() > 100:
			raise DiskError("the disk is full")
		real(self, f, data)

	monkeypatch.setattr(Disk, "write", write)
	with pytest.warns(UserWarning, match="not combined: the disk is full"):
		mine(DATA, output=tmp_path / "run", combine=True, **how)
	names = contents(tmp_path / "run")
	assert "size-0002.instances.bin" in names
	assert "all.instances.bin" not in names
	assert check_run(tmp_path / "run") == []


def test_a_smaller_file_that_does_not_fit_is_not_left_behind(tmp_path, monkeypatch):
	how = {"min_instances": 1, "save_instances": "all"}
	real = Disk.write
	left = 0

	def write(self, f, data):
		nonlocal left
		path = Path(f.name)
		if path.suffix == ".part" and path.with_suffix("").exists():
			left -= 1
			if left < 0:
				raise DiskError("the disk is full")
		real(self, f, data)

	monkeypatch.setattr(Disk, "write", write)
	# The first write that fails is in opening the file, the last one in closing it.
	for writes in range(1000):
		left = writes
		folder = tmp_path / str(writes)
		miner = Miner(DATA, output=folder, **how)
		for _ in range(3):
			miner.step()
		miner.finish()
		assert not any(".part" in name for name in contents(folder))
		if left >= 0:
			break
	assert writes > 3
	assert resume(folder, max_size=3) == mine(DATA, max_size=3, **how)


Usage = namedtuple("Usage", "total used free")


@pytest.mark.parametrize(
	"free, used, expected",
	[
		(100 * GB, 0, 10 * GB),
		(16 * GB, 0, 8 * GB),
		(8 * GB, 0, 3 * GB),
		(7 * GB, 1 * GB, 3 * GB),
	],
)
def test_the_default_limit(tmp_path, monkeypatch, free, used, expected):
	monkeypatch.setattr(shutil, "disk_usage", lambda path: Usage(0, 0, free))
	assert disk_limit(tmp_path / "not" / "there", None, used) == expected


def test_a_limit_must_fit(tmp_path, monkeypatch):
	monkeypatch.setattr(shutil, "disk_usage", lambda path: Usage(0, 0, 5 * GB))
	assert disk_limit(tmp_path, 5 * GB) == 5 * GB
	with pytest.raises(MiningError, match="only 5,000,000,000 bytes are free"):
		mine(DATA, output=tmp_path / "run")
	with pytest.raises(MiningError, match="only 5,000,000,000 are free"):
		mine(DATA, output=tmp_path / "run", max_disk=5 * GB + 1)
	assert not (tmp_path / "run").exists()


def test_other_programs_can_fill_the_disk(tmp_path, monkeypatch):
	monkeypatch.setattr(disk_module, "LOOK_AGAIN", 1)
	folder = tmp_path / "run"
	miner = Miner(DATA, output=folder)
	miner.step()
	with monkeypatch.context() as patch:
		patch.setattr(shutil, "disk_usage", lambda path: Usage(0, 0, 3))
		with pytest.raises(DiskError, match="the disk is full"):
			miner.step()
	assert miner.size == 0
	miner.step()  # the search can go on from where it was
	assert miner.size == 1


def test_a_folder_must_be_new(tmp_path):
	(tmp_path / "data.itgm").write_text("mine")
	with pytest.raises(MiningError, match="is not empty"):
		mine(DATA, output=tmp_path)
	with pytest.raises(MiningError, match="is not empty"):
		mine(DATA, max_size=1).save(tmp_path)
	assert contents(tmp_path) == {"data.itgm": b"mine"}
	Miner(DATA, output=tmp_path / "run").step()
	with pytest.raises(MiningError, match="can be resumed"):
		mine(DATA, output=tmp_path / "run")
	(tmp_path / "empty").mkdir()
	assert mine(DATA, output=tmp_path / "empty", max_size=1).complete


def test_names_that_cannot_be_written_leave_no_folder(tmp_path):
	data = Dataset(
		Graph(2, vertex_labels=[0, 0]), LabelMaps(vertex=LabelMap([" bad "]))
	)
	with pytest.raises(ValueError, match="cannot be written"):
		mine(data, output=tmp_path / "run")
	assert not (tmp_path / "run").exists()


def test_what_cannot_be_resumed(tmp_path):
	with pytest.raises(MiningError, match="holds no saved run"):
		resume(tmp_path)
	result = Miner(cycle(4))
	result.step()
	result.finish().save(tmp_path / "memory")
	with pytest.raises(MiningError, match="ran in memory"):
		resume(tmp_path / "memory")


def test_a_shortened_file_cannot_be_resumed(tmp_path):
	miner = Miner(DATA, output=tmp_path / "run")
	miner.step()
	miner.step()
	miner._store.close()
	path = tmp_path / "run" / "patterns.itgm"
	path.write_bytes(path.read_bytes()[:-1])
	with pytest.raises(MiningError, match="damaged"):
		resume(tmp_path / "run")

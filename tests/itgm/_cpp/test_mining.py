"""Tests for src/itgm/_cpp/mining.py: the search in C++ against the pure one."""

import gc
import os
import threading
import weakref
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Dataset, Graph, LabelMap, LabelMaps, _backend
from itgm.compression import Mode
from itgm.errors import MiningError
from itgm.mining import Miner, mine, resume
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.result import ExtensionGraph, MinedPattern, MiningResult
from itgm.mining.scoring import SELECTIONS
from tests.itgm.mining.helpers import (
	complete,
	cycle,
	mining_collections,
	mining_graphs,
	multi_label_graphs,
	star,
)

try:
	cpp = _backend.load("cpp")
except ImportError:
	if os.environ.get("ITGM_REQUIRE_CPP", "") not in {"", "0"}:
		raise
	pytest.skip("the C++ extension is not built", allow_module_level=True)

pure = _backend.load("python")


def on(backend, function, *args, **kwargs):
	"""Call ``function`` with ``backend`` in use."""
	before = _backend.active()
	_backend.activate(backend)
	try:
		return function(*args, **kwargs)
	finally:
		_backend.activate(before)


def rounded(x):
	"""``x`` with the lengths in it rounded. Theoretical lengths can differ in their
	last digits, because Python's ``sum`` makes up for rounding (since Python 3.12) and
	C++ adds up plainly."""
	if isinstance(x, float):
		return round(x, 6)
	if isinstance(x, (list, tuple)):
		return [rounded(y) for y in x]
	if isinstance(x, (MinedPattern, MiningResult, ExtensionGraph)):
		left_out = {"_origin", "joined"}  # the data and the settings
		names = getattr(x, "__dataclass_fields__", ("patterns", "links"))
		return [rounded(getattr(x, name)) for name in names if name not in left_out]
	return x


def everything(result):
	"""All that a result holds, with the exact numbers that every instance list has."""
	graph = result.extension_graph
	kept = {}
	if result._origin.settings.save_instances == "all":
		saved = result.patterns if graph is None else graph.patterns
		kept = {p.id: result.instances(p.id).numbers for p in saved}
	return rounded(result), kept


def contents(folder):
	return {path.name: path.read_bytes() for path in Path(folder).iterdir()}


data_graphs = st.one_of(
	mining_graphs(max_vertices=8, max_edges=9),
	multi_label_graphs(5, 5),
	mining_collections(max_vertices=8, max_edges=8),
)
plain = st.fixed_dictionaries(
	{
		"duplicates": st.sampled_from(list(CHECKS)),
		"automorphisms": st.sampled_from(AUTOMORPHISMS),
		"mode": st.sampled_from(Mode),
		"selection": st.sampled_from(SELECTIONS),
		"min_instances": st.integers(1, 3),
		"top_k": st.sampled_from([1, 4, 10**12]),
		"theoretical": st.booleans(),
		"save_instances": st.sampled_from(["chosen", "all"]),
		"extension_graph": st.booleans(),
	}
)
beam = st.fixed_dictionaries(
	{"search": st.just("beam"), "beam_width": st.sampled_from([1, 2, 5, 10**12])}
)
how = st.builds(lambda x, y: x | y, plain, st.one_of(st.just({}), beam))
ordered = st.fixed_dictionaries(
	{
		"search": st.sampled_from(["depth-first", "best-first"]),
		"max_patterns": st.sampled_from([None, 1, 10, 40, 10**12]),
	}
)
walks = st.fixed_dictionaries(
	{
		"search": st.just("random"),
		"max_patterns": st.sampled_from([None, 10, 40]),
		"draws": st.sampled_from([None, 1, 2, 1000]),
		"seed": st.one_of(st.none(), st.integers(0, 2**64 - 1)),
	}
)
in_memory = st.one_of(
	how, st.builds(lambda x, y: x | y, plain, st.one_of(ordered, walks))
)


@settings(max_examples=200)
@given(data_graphs, in_memory)
def test_both_backends_find_the_same(data, how):
	"""The same patterns, built the same way, with the same IDs, scores, links and
	instance lists."""
	ours, theirs = (on(x, mine, data, max_size=4, **how) for x in (cpp, pure))
	assert everything(ours) == everything(theirs)
	if not how["theoretical"]:
		assert ours == theirs
	for a, b in zip(ours.patterns, theirs.patterns, strict=True):
		assert type(a.mdl) is type(b.mdl)
		assert a.graph.edges == b.graph.edges


@settings(max_examples=40)
@given(data_graphs, how, st.integers(0, 3), st.booleans())
def test_both_backends_write_the_same_files(tmp_path_factory, data, how, size, swap):
	"""Also when one of them goes on with a search that the other one started."""
	how = how | {"theoretical": False}
	folder = tmp_path_factory.mktemp("runs")
	first, second = (pure, cpp) if swap else (cpp, pure)
	full = on(second, mine, data, max_size=4, output=folder / "full", **how)

	def stop(status):
		if status.event == "size" and status.size == size:
			status.stop()

	part = on(first, mine, data, max_size=4, output=folder / "part", watch=stop, **how)
	if not part.complete:
		assert part.largest_size == size
		part = on(second, resume, folder / "part")
	assert part == full
	assert contents(folder / "part") == contents(folder / "full")


@settings(max_examples=100)
@given(data_graphs, in_memory, st.integers(1, 40))
def test_both_backends_ask_the_same(data, how, stop_at):
	"""The functions are called with the same patterns in the same order, and what they
	say has the same effect."""

	def run(backend):
		log = []

		def importance(c):
			log.append(("importance", c.graph, c.size, c.instances, c.optimal))
			return c.bits_saved / 7 - c.num_instances

		def filter(c):
			seen = (c.graph, c.size, list(c.all_instances), c.vertex_names)
			seen += (c.num_graphs, c.instances_by_graph)
			log.append(("filter", *seen, c.pattern_length, c.data_length))
			return ("keep", "hide", "keep", "prune", True)[
				(len(c.all_instances) + c.graph.num_vertices) % 5
			]

		def watch(s):
			numbers = (s.event, s.size, s.found, s.extended, s.to_extend)
			log.append((*numbers, s.pattern, s.best, s.sizes))
			if len(log) >= stop_at * 5:
				s.stop(" enough \n now ")

		result = mine(
			data, max_size=3, importance=importance, filter=filter, watch=watch, **how
		)
		return everything(result), rounded(log)

	assert on(cpp, run, cpp) == on(pure, run, pure)


def test_the_filter_and_the_importance_see_one_object():
	seen = []
	on(
		cpp,
		mine,
		cycle(6),
		max_size=2,
		selection="greedy",
		filter=lambda c: seen.append(c) or True,
		importance=lambda c: seen.append(c) or 1,
	)
	assert len(seen) == 6
	assert all(a is b for a, b in zip(seen[::2], seen[1::2], strict=True))


def test_candidates_can_be_kept():
	"""What was not looked at during the search can still be asked for after it."""
	kept = []
	result = on(cpp, mine, complete(6), max_size=3, filter=lambda c: not kept.append(c))
	del result
	gc.collect()
	assert [c.mdl for c in kept if c.size] == [
		p.mdl
		for p in on(
			pure,
			mine,
			complete(6),
			max_size=3,
			selection="greedy",
			extension_graph=True,
		).extension_graph.patterns
		if p.size
	]


def test_label_names():
	maps = LabelMaps(vertex=LabelMap(["a", "b"]))
	data = Dataset(Graph(2, (), [0, 1]), maps)
	names = set()
	on(
		cpp,
		mine,
		data,
		min_instances=1,
		filter=lambda c: names.update(*c.vertex_names) or True,
	)
	assert names == {"a", "b"}


@pytest.mark.parametrize("backend", [cpp, pure])
@pytest.mark.parametrize("place", ["filter", "importance", "watch"])
def test_a_search_is_not_searched_while_it_is_busy(backend, place):
	def again(_):
		for call in (miner.step, miner.count_next):
			with pytest.raises(MiningError, match="busy"):
				call()
		return 1 if place == "importance" else True

	miner = on(backend, Miner, cycle(8), **{place: again})
	for _ in range(3):
		miner.step()
	assert miner.size == 2
	assert miner.count_next() == 16


@pytest.mark.parametrize("backend", [cpp, pure])
def test_a_failed_step_can_be_followed_by_a_result(backend):
	def fail(candidate):
		if candidate.size == 2:
			raise ZeroDivisionError("mine")
		return True

	miner = on(backend, Miner, cycle(8), filter=fail)
	miner.step()
	miner.step()
	before = miner.result()
	with pytest.raises(ZeroDivisionError, match="mine"):
		miner.step()
	assert miner.result() == before
	assert miner.size == 1


def test_a_search_is_freed():
	"""A function that refers to the search does not keep it alive for ever."""

	def start():
		box = []
		miner = on(cpp, Miner, cycle(5), watch=lambda status: box)
		box.append(miner)
		miner.step()
		return weakref.ref(miner)

	gone = start()
	gc.collect()
	assert gone() is None


def test_other_threads_run_during_a_step():
	"""A step lets go of Python, and results can be read meanwhile."""
	# Large enough that the last step takes a few tenths of a second: a busy machine can
	# leave this thread waiting for longer than a short step takes.
	miner = on(cpp, Miner, complete(10), save_instances="all", selection="greedy")
	for _ in range(4):
		miner.step()
	before = miner.result()
	thread = threading.Thread(target=miner.step)
	thread.start()
	reads = 0
	while thread.is_alive():
		result = miner.result()
		if result.largest_size == 3:
			assert result == before
			assert len(result.instances(1)) == 45
			reads += 1
	thread.join()
	assert reads > 0
	assert miner.size == 4


def test_the_store():
	store = cpp.memory_store("none")
	assert len(store) == 0
	with pytest.raises(MiningError, match="not in memory"):
		store.load(3)
	miner = on(cpp, Miner, star(4), min_instances=1)
	miner.step()
	assert list(miner._store.load(0).rows()) == [((v,), ()) for v in range(5)]

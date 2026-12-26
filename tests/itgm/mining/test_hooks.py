"""Tests for src/itgm/mining/hooks.py, and for searches with functions."""

import math
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Dataset, Graph, _backend, _pure
from itgm.codes import canonical_graph
from itgm.errors import MiningError
from itgm.io import read_dataset
from itgm.mining import Miner, Verdict, check_run, mine, open_run, resume
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.saved import save_result
from tests.itgm.mining.helpers import (
	ANY,
	brute_force,
	complete,
	mining_graphs,
	most_disjoint,
	multi_label_graphs,
	undirected,
)
from tests.itgm.mining.test_disk import DATA, KEEP, contents

pytestmark = pytest.mark.usefixtures("each_backend")

TOY = Path(__file__).parents[3] / "docs" / "examples" / "toy-labeled-graph"
GRAPHS = st.one_of(
	mining_graphs(max_vertices=7, max_edges=8, labelings=ANY), multi_label_graphs(5, 4)
)


def toy():
	path = TOY / "toy-labeled-graph"
	return read_dataset(f"{path}.itgm", labels=f"{path}.labels")


def code(graph, salt=0):
	"""A number that depends on the pattern but not on how its vertices are numbered."""
	degrees = [0] * graph.num_vertices
	for e in graph.edges:
		for v in e.all_vertices():
			degrees[v] += 1
	parts = zip(degrees, map(sorted, graph.vertex_labels), strict=True)
	labels = sorted((type(e).__name__, sorted(e.labels)) for e in graph.edges)
	text = repr((salt, sorted(parts), labels))
	return sum((i + 1) * ord(c) for i, c in enumerate(text))


def verdicts(salt):
	return lambda c: ["keep", "keep", "hide", "prune"][code(c.graph, salt) % 4]


def reachable(data, max_size, minimum, verdict):
	"""The verdict on every pattern that can be built without a pruned one, by brute
	force: a larger instance is reached from one that is part of it."""
	found = brute_force(data, max_size, vertices=True)
	kept, reached = {}, set()

	def steps(instance):
		"""``instance`` with one edge or label less, when that leaves an instance."""
		edges, vertex_labels, edge_labels = instance
		for v, label in vertex_labels:
			if sum(x == v for x, _ in vertex_labels) > 1:
				yield edges, vertex_labels - {(v, label)}, edge_labels
		for e, label in edge_labels:
			if sum(x == e for x, _ in edge_labels) > 1:
				yield edges, vertex_labels, edge_labels - {(e, label)}
		for e in edges:
			rest = edges - {e}
			left = {v for x in rest for v in data.edges[x].all_vertices()}
			labels = [label for x, label in edge_labels if x == e]
			lost = [v for v, _ in vertex_labels if v not in left]
			if len(labels) <= 1 and len(lost) == len(set(lost)):
				yield (
					rest,
					frozenset(x for x in vertex_labels if x[0] in left),
					frozenset(x for x in edge_labels if x[0] != e),
				)

	for key, instances in sorted(found.items(), key=lambda x: size_of(x[0])):
		if most_disjoint([frozenset(u) for _, u, _ in instances.values()]) < minimum:
			continue
		start = size_of(key) == 0 or (key.num_edges() == 1 and size_of(key) == 1)
		if not start and not any(s in reached for x in instances for s in steps(x)):
			continue
		answer = verdict(key)
		if answer != "prune":
			kept[key] = answer
			reached.update(instances)
	return kept


def size_of(graph):
	sets = [*graph.vertex_labels, *(e.labels for e in graph.edges)]
	return graph.num_edges() + sum(max(len(x) - 1, 0) for x in sets)


# -- filter -----------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
	GRAPHS,
	st.integers(0, 50),
	st.integers(1, 2),
	st.sampled_from(list(CHECKS)),
	st.sampled_from(AUTOMORPHISMS),
)
def test_a_filter_leaves_what_can_be_built_without_pruned_patterns(
	data, salt, minimum, duplicates, automorphisms
):
	asked = []

	def verdict(c):
		asked.append(canonical_graph(c.graph))
		return verdicts(salt)(c)

	result = mine(
		data,
		top_k=10**6,  # more than there can be
		max_size=3,
		min_instances=minimum,
		duplicates=duplicates,
		automorphisms=automorphisms,
		extension_graph=True,
		filter=verdict,
		importance=lambda c: c.bits_saved,
	)
	found = {
		canonical_graph(p.graph): "hide" if p.hidden else "keep"
		for p in result.extension_graph.patterns
	}
	expected = reachable(
		data, 3, minimum, lambda g: ["keep", "keep", "hide", "prune"][code(g, salt) % 4]
	)
	assert found == expected
	assert len(asked) == len(set(asked))  # it is asked once about each pattern
	assert {canonical_graph(p.graph) for p in result.patterns} == {
		g for g, answer in expected.items() if answer == "keep"
	}


def test_hiding_only_leaves_patterns_out_of_the_best():
	def filter(c):
		return "keep" if c.graph.num_edges() == 2 else "hide"

	plain = mine(DATA, top_k=1000, max_size=3, extension_graph=True)
	result = mine(DATA, top_k=1000, max_size=3, extension_graph=True, filter=filter)
	assert result.patterns == tuple(p for p in plain.patterns if p.size == 2) != ()
	assert result.sizes == plain.sizes
	assert result.extension_graph.links == plain.extension_graph.links


def test_a_pruned_pattern_can_be_passed_by():
	"""The path 0-0-1 can be built from its edge 0-1 when its edge 0-0 is pruned."""
	data = undirected(6, [(0, 1), (1, 2), (3, 4), (4, 5)], [0, 0, 1, 0, 0, 1])

	def filter(c):
		return sorted(c.graph.vertex_labels) != [{0}, {0}]

	result = mine(data, extension_graph=True, filter=filter)
	sizes = [p.size for p in result.extension_graph.patterns]
	assert sizes == [0, 0, 1, 2]
	assert result.complete
	assert result.stopped == (
		"no larger pattern has enough instances and passes the filter"
	)


def test_pruning_by_the_graph_does_not_score(monkeypatch):
	# In C++, cpp/tests/itgm/mining/test_hooks.cpp tests this.
	monkeypatch.setattr(_backend, "_active", _pure)
	miner = Miner(DATA, filter=lambda c: c.size == 0)
	scored = []
	scorer = miner._search._scorer
	real = scorer.select
	monkeypatch.setattr(
		scorer,
		"select",
		lambda graph, *args: scored.append(graph) or real(graph, *args),
	)
	miner.step()
	miner.step()
	assert miner.finished
	assert all(not g.edges for g in scored)


@pytest.mark.parametrize(
	"answer, expected",
	[
		(True, Verdict.KEEP),
		(False, Verdict.PRUNE),
		("keep", Verdict.KEEP),
		("hide", Verdict.HIDE),
		("prune", Verdict.PRUNE),
		(Verdict.HIDE, Verdict.HIDE),
	],
)
def test_verdicts(answer, expected):
	assert Verdict.of(answer) is expected


@pytest.mark.parametrize("answer", [None, 1, "drop", []])
def test_bad_verdicts(answer):
	with pytest.raises(MiningError, match="the filter must return True, False"):
		mine(DATA, filter=lambda c: answer)


# -- importance -------------------------------------------------------------------


@settings(max_examples=60, deadline=None)
@given(GRAPHS, st.integers(0, 50), st.integers(1, 5))
def test_importance_decides_the_ranking(data, salt, k):
	def importance(c):
		return code(c.graph, salt) % 7 - 3

	result = mine(data, k, max_size=3, extension_graph=True, importance=importance)
	every = result.extension_graph.patterns
	assert all(p.importance == importance(p) for p in every)
	order = sorted(every, key=lambda p: (-p.importance, p.mdl, p.size))
	assert [(p.importance, p.mdl, p.size) for p in result.patterns] == [
		(p.importance, p.mdl, p.size) for p in order[:k]
	]


@pytest.mark.parametrize("theoretical", [False, True])
def test_bits_saved_as_importance_is_the_plain_ranking(theoretical):
	how = {"top_k": 1000, "max_size": 4, "theoretical": theoretical}
	plain = mine(DATA, **how).patterns
	result = mine(DATA, importance=lambda c: c.bits_saved, **how).patterns
	assert len(result) > len(plain) > 0  # patterns that save nothing count too
	assert [p.id for p in result[: len(plain)]] == [p.id for p in plain]
	for p in result:
		assert p.importance == p.bits_saved


def test_importance_is_asked_again_about_rescored_patterns():
	"""With two stages, the reported importance goes with the reported score."""
	data = complete(8)
	how = {"max_size": 3, "importance": lambda c: c.bits_saved}
	for p in mine(data, **how).patterns:
		assert p.importance == p.bits_saved
	asked = []

	def importance(c):
		asked.append(c.size)
		return c.bits_saved

	mine(data, max_size=1, importance=importance, selection="greedy")
	assert asked == [0, 1]
	mine(data, max_size=1, importance=importance)
	assert asked == [0, 1, 0, 0, 1, 1]


def test_other_numbers():
	for value in (Fraction(1, 2), True, math.inf, -math.inf, 3):
		best = mine(DATA, max_size=1, importance=lambda c, x=value: x).patterns[0]
		assert best.importance == float(value)
	for value in (None, "1", math.nan, 1j):
		with pytest.raises(MiningError, match="must return a number"):
			mine(DATA, importance=lambda c, x=value: x)


# -- what a candidate says --------------------------------------------------------


@settings(max_examples=40, deadline=None)
@given(GRAPHS)
def test_a_candidate_agrees_with_the_result(data):
	seen = {}

	def importance(c):
		seen[canonical_graph(c.graph)] = (
			c.size,
			c.num_instances,
			c.pattern_length,
			c.data_length,
			c.mdl,
			c.bits_saved,
			c.uncompressed,
			c.optimal,
			c.instances,
		)
		assert len(c.all_instances) == c.num_instances
		assert set(c.instances) <= set(c.all_instances)
		assert c.vertex_names == c.graph.vertex_labels  # they have no names
		return 0

	result = mine(data, max_size=2, extension_graph=True, importance=importance)
	assert len(seen) == len(result.extension_graph.patterns)
	for p in result.extension_graph.patterns:
		assert seen[canonical_graph(p.graph)] == (
			p.size,
			p.num_instances,
			p.pattern_length,
			p.data_length,
			p.mdl,
			p.bits_saved,
			p.uncompressed,
			p.optimal,
			p.instances,
		)


def test_label_names():
	names = set()

	def filter(c):
		assert c.data == data
		assert repr(c).startswith("<Candidate of size")
		names.update(*c.vertex_names, *c.edge_names)
		return True

	data = toy()
	mine(data, max_size=1, filter=filter)
	assert {"Person", "Male", "Friend", "Income"} <= names
	assert all(isinstance(x, str) for x in names)


def true_share(c):
	"""The dissertation's concern: attributes are artificial structure."""
	if not c.graph.edges:
		return 0
	friends = sum("Friend" in names for names in c.edge_names)
	return c.bits_saved * friends / len(c.graph.edges)


def test_scaling_by_true_structure():
	best = mine(toy(), top_k=1, max_size=5, importance=true_share).patterns[0]
	plain = mine(toy(), top_k=1, max_size=5).patterns[0]
	assert best.id != plain.id
	assert best.bits_saved < plain.bits_saved
	assert best.importance > 0


# -- watch ------------------------------------------------------------------------


def test_what_watch_is_told():
	calls = []
	result = mine(DATA, max_size=3, extension_graph=True, watch=calls.append)
	assert result == mine(DATA, max_size=3, extension_graph=True)
	assert [s.size for s in calls if s.event == "size"] == [0, 1, 2, 3]
	assert [s.found for s in calls if s.event == "size"] == [
		x.patterns for x in result.sizes
	]
	patterns = [s.pattern for s in calls if s.event == "pattern"]
	assert [p.id for p in patterns] == [p.id for p in result.extension_graph.patterns]
	assert all((s.pattern is None) == (s.event != "pattern") for s in calls)
	for size in (1, 2, 3):
		extended = [s for s in calls if (s.event, s.size) == ("extended", size)]
		count = result.sizes[size - 1].patterns
		assert [s.extended for s in extended] == list(range(1, count + 1))
		assert {s.to_extend for s in extended} == {count}
	seconds = [s.seconds for s in calls]
	assert seconds == sorted(seconds)
	assert seconds[0] >= 0


def test_the_best_so_far(tmp_path):
	best = []

	def watch(status):
		if status.event == "size":
			best.append((status.best, status.sizes))
			if status.size == 2:
				status.result().save(tmp_path / "so-far")

	mine(DATA, max_size=3, watch=watch)
	for size, (patterns, sizes) in enumerate(best):
		result = mine(DATA, max_size=size)
		assert (patterns, sizes) == (result.patterns, result.sizes)
	with open_run(tmp_path / "so-far") as run:
		assert run.top[0].id == best[2][0][0].id
		assert not run.complete


def stop_at(event, size, reason="enough"):
	def watch(status):
		if (status.event, status.size) == (event, size):
			status.stop(reason)

	return watch


@pytest.mark.parametrize("event", ["pattern", "extended", "size"])
@pytest.mark.parametrize("on_disk", [False, True])
def test_stopping(tmp_path, event, on_disk):
	done = 2 if event == "size" else 1
	how = {"max_size": 4, "save_instances": "all"}
	folder = tmp_path / "run" if on_disk else None
	result = mine(DATA, output=folder, watch=stop_at(event, 2), **how)
	assert (result.complete, result.stopped) == (False, "enough")
	assert result.largest_size == done
	assert result.patterns == mine(DATA, max_size=done).patterns
	for p in result.patterns:
		assert len(result.instances(p.id)) == p.num_instances
	if on_disk:
		assert check_run(folder) == []
		with open_run(folder) as run:
			assert (run.state, run.stopped) == ("stopped", "enough")
		assert resume(folder) == mine(DATA, **how)


def test_stopping_when_nothing_is_left_to_do():
	assert mine(DATA, max_size=2, watch=stop_at("size", 2)).complete
	whole = mine(DATA)
	result = mine(DATA, watch=stop_at("size", whole.largest_size))
	assert result == whole


def test_stopping_a_miner():
	miner = Miner(DATA, watch=stop_at("pattern", 1, " two\nlines "))
	while not miner.finished:
		miner.step()
	assert (miner.size, miner.stopped) == (0, "two lines")
	result = miner.finish()
	assert (result.complete, result.stopped) == (False, "two lines")
	with pytest.raises(MiningError, match="is finished"):
		miner.step()


def test_functions_must_be_functions():
	for name in ("importance", "filter", "watch"):
		with pytest.raises(MiningError, match=f"{name} must be a function"):
			mine(DATA, **{name: 3})


# -- results folders --------------------------------------------------------------


def functions(salt):
	return {
		"filter": verdicts(salt),
		"importance": lambda c: c.bits_saved * (1 + code(c.graph, salt) % 5) / 7,
	}


@settings(max_examples=60, deadline=None)
@given(GRAPHS, st.integers(0, 50), st.sampled_from(KEEP))
def test_disk_and_memory_agree(tmp_path_factory, data, salt, keep):
	folder = tmp_path_factory.mktemp("run")
	how = {"max_size": 3, "min_instances": 1, **keep, **functions(salt)}
	memory = mine(data, **how)
	disk = mine(data, output=folder / "disk", **how)
	assert memory == disk
	save_result(memory, folder / "memory")
	assert contents(folder / "memory") == contents(folder / "disk")
	assert check_run(folder / "disk") == []
	with open_run(folder / "disk") as run:
		assert run.settings.importance and run.settings.filter
		if keep["save_instances"] != "none":
			assert run.result() == memory


@pytest.mark.parametrize("keep", KEEP)
def test_resuming_with_functions(tmp_path, keep):
	"""Stopped at any call of ``watch``, or by an exception in a function."""
	how = {"max_size": 3, "min_instances": 1, **keep}
	calls = []
	whole = mine(
		DATA, output=tmp_path / "whole", watch=calls.append, **how, **functions(1)
	)
	assert whole.patterns
	for last in range(0, len(calls) - 1, 3):
		folder, count = tmp_path / str(last), iter(range(len(calls)))

		def watch(status, last=last, count=count):
			if next(count) == last:
				if last % 2:
					raise ZeroDivisionError
				status.stop()

		try:
			mine(DATA, output=folder, watch=watch, **how, **functions(1))
		except ZeroDivisionError:
			assert last % 2
		assert check_run(folder) == []
		again = resume(folder, **functions(1))
		if keep["save_instances"] != "none":
			assert again == whole
		assert contents(folder) == contents(tmp_path / "whole")


def test_resume_needs_the_same_functions(tmp_path):
	def start(name, **how):
		mine(DATA, output=tmp_path / name, watch=stop_at("size", 1), **how)
		return tmp_path / name

	both = functions(1)
	folder = start("both", **both)
	with pytest.raises(MiningError, match="a function for importance"):
		resume(folder)
	with pytest.raises(MiningError, match="a function for filter"):
		resume(folder, importance=both["importance"])
	assert resume(folder, **both) == mine(DATA, **both)
	folder = start("plain")
	with pytest.raises(MiningError, match="was started without filter"):
		resume(folder, filter=both["filter"])
	assert resume(folder) == mine(DATA)


def test_a_folder_without_functions_does_not_mention_them(tmp_path):
	mine(DATA, max_size=1, output=tmp_path / "run")
	assert "importance.bin" not in contents(tmp_path / "run")
	text = (tmp_path / "run" / "run.txt").read_text()
	assert "importance" not in text and "filter" not in text


def test_a_damaged_importance_file(tmp_path):
	folder = tmp_path / "run"
	mine(DATA, max_size=2, output=folder, extension_graph=True, **functions(1))
	path = folder / "importance.bin"
	data = path.read_bytes()
	path.write_bytes(data[:40] + data[56:72] + data[40:56] + data[72:])
	assert any("importance.bin" in x for x in check_run(folder))
	path.unlink()
	assert any("importance.bin" in x for x in check_run(folder))


def test_data_can_be_a_graph_or_a_dataset():
	graph = Graph(2, DATA.edges[:1])
	for data in (graph, Dataset(graph)):
		seen = []
		mine(data, min_instances=1, filter=lambda c, s=seen: s.append(c.data) or True)
		assert set(seen) == {Dataset(graph)}

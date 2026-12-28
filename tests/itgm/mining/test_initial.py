"""Tests for src/itgm/mining/initial.py, and for searches from initial patterns."""

import shutil
from itertools import combinations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, Labeling, UndirectedEdge, _backend
from itgm.codes import canonical_graph
from itgm.errors import MiningError
from itgm.graphs import Dataset, Directedness, LabelMap, LabelMaps
from itgm.graphs.graph_type import GraphType
from itgm.mining import Miner, check_run, mine, miner, open_run, resume
from itgm.mining.duplicates import CHECKS
from itgm.mining.extend import Extender
from itgm.mining.initial import InitialPatterns, is_connected, pattern_size
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.settings import ONE_AT_A_TIME, SEARCHES
from tests.conftest import load_backend
from tests.itgm.mining.helpers import (
	ANY,
	brute_force,
	complete,
	cycle,
	identities,
	mining_graphs,
	most_disjoint,
	multi_label_graphs,
	star,
	undirected,
)
from tests.itgm.mining.test_disk import contents

pytestmark = pytest.mark.usefixtures("each_backend")

GRAPHS = st.one_of(
	mining_graphs(max_vertices=7, max_edges=7, labelings=ANY), multi_label_graphs(4, 4)
)
ALL = {"top_k": 1000, "extension_graph": True, "save_instances": "all"}


@st.composite
def with_initial(draw, most=3):
	"""A data graph, patterns that occur in it, all patterns of size up to 4, and those
	that contain one of the initial ones."""
	data = draw(GRAPHS)
	found = brute_force(data, 4, vertices=True)
	some = st.sampled_from(sorted(found, key=lambda g: (pattern_size(g), repr(g))))
	initial = draw(st.lists(some, min_size=1, max_size=most))
	seeds = [x for g in initial for x in found[g]]
	expected = {
		g: instances
		for g, instances in found.items()
		if any(contains(x, y) for x in instances for y in seeds)
	}
	return data, initial, expected


def contains(whole, part):
	"""Whether an instance, as in ``identity``, contains another."""
	edges, vertices, labels = whole
	return part[0] <= edges and part[1] <= vertices and part[2] <= labels


def named(result):
	"""The patterns of a result with their instances, and the links between them."""
	patterns = result.extension_graph.patterns
	names = [canonical_graph(p.graph) for p in patterns]
	assert len(set(names)) == len(names)
	found = {
		name: (p.size, p.mdl, identities(p.graph, result.instances(p.id)))
		for name, p in zip(names, patterns, strict=True)
	}
	links = {(names[a], names[b]) for a, b in result.extension_graph.links}
	return found, links


@settings(max_examples=150, deadline=None)
@given(
	with_initial(),
	st.integers(1, 2),
	st.sampled_from(list(CHECKS)),
	st.sampled_from(AUTOMORPHISMS),
	st.sampled_from([x for x in SEARCHES if x != "beam"]),
)
def test_it_finds_what_contains_an_initial_pattern(
	drawn, minimum, duplicates, automorphisms, search
):
	data, initial, expected = drawn
	how = {
		**ALL,
		"max_size": 4,
		"min_instances": minimum,
		"selection": "greedy",
		"search": search,
	}
	result = mine(
		data,
		initial_patterns=initial,
		duplicates=duplicates,
		automorphisms=automorphisms,
		**how,
	)
	found, links = named(result)
	assert result.complete and result.exhaustive
	assert {g: ids for g, (_, _, ids) in found.items()} == {
		g: set(instances)
		for g, instances in expected.items()
		if most_disjoint([frozenset(used) for _, used, _ in instances.values()])
		>= minimum
	}
	# The full search gives the same scores, and the same steps between patterns with
	# edges.
	full, all_links = named(mine(data, **how))
	assert found.items() <= full.items()
	assert {(a, b) for a, b in links if a.edges or not b.edges} == {
		(a, b) for a, b in all_links if a in found and b in found
	}
	for a, b in links:
		assert pattern_size(b) == pattern_size(a) + 1


@settings(max_examples=60, deadline=None)
@given(with_initial(), st.sampled_from(SEARCHES), st.sampled_from(AUTOMORPHISMS))
def test_the_backends_agree(drawn, search, automorphisms):
	"""Including the numbers of the patterns, and how instances are laid."""
	data, initial, _ = drawn
	how = {**ALL, "max_size": 4, "search": search, "automorphisms": automorphisms}
	if search == "beam":
		how["beam_width"] = 3
	before, results = _backend.active(), []
	try:
		for name in _backend.BACKENDS:
			_backend.activate(load_backend(name))
			result = mine(data, initial_patterns=initial, **how)
			every = [
				list(result.instances(p.id)) for p in result.extension_graph.patterns
			]
			results.append((result, every))
	finally:
		_backend.activate(before)
	assert all(x == results[0] for x in results)


@settings(max_examples=60, deadline=None)
@given(
	with_initial(),
	st.sampled_from(SEARCHES),
	st.lists(st.integers(1, 12), min_size=1, max_size=4),
)
def test_disk_and_memory_agree(tmp_path_factory, drawn, search, stops):
	"""The same result and files, wherever the search is stopped and resumed."""
	data, initial, _ = drawn
	folder = tmp_path_factory.mktemp("run")
	how = {**ALL, "max_size": 4, "search": search, "min_instances": 1}
	expected = mine(data, initial_patterns=initial, **how)
	expected.save(folder / "memory")

	def stopping(after):
		def watch(status):
			nonlocal after
			after -= 1
			if after == 0:
				status.stop()

		return watch

	disk = folder / "disk"
	result = mine(
		data, initial_patterns=initial, output=disk, watch=stopping(stops[0]), **how
	)
	for after in [*stops[1:], 0]:
		if not result.complete:
			with open_run(disk) as run:
				assert len(run.initial_patterns) == len(initial)
			assert check_run(disk) == []
			result = resume(disk, watch=stopping(after))
	assert result.complete
	if search in ONE_AT_A_TIME:
		# A pattern whose extension was interrupted gives its children other numbers.
		assert named(result) == named(expected)
	else:
		assert result == expected
		assert contents(disk) == contents(folder / "memory")
	assert check_run(disk) == check_run(folder / "memory") == []
	with open_run(disk) as run:
		assert run.result() == result
	shutil.rmtree(folder)


@settings(max_examples=100, deadline=None)
@given(GRAPHS)
def test_the_instances_are_those_of_the_search(data):
	x = Extender(data, from_vertices=True)
	for graph, instances in [*x.single_vertices(), *x.single_edges()]:
		size = pattern_size(graph)
		((_, found),) = InitialPatterns(x, [graph, graph]).of_size(size)
		assert [x.key(graph, *row) for row in found.rows()] == [
			x.key(graph, *row) for row in instances.rows()
		]


# -- examples -------------------------------------------------------------------------


def path(n, labels=None):
	return undirected(n, [(i, i + 1) for i in range(n - 1)], labels)


def path_of(labels):
	return path(len(labels), labels)


def test_a_pattern_that_grows_into_another_one():
	data = path_of([0, 1, 2, 0, 1, 2])
	small, large = path_of([0, 1]), path_of([0, 1, 2])
	result = mine(data, max_size=3, initial_patterns=[large, small], **ALL)
	assert [x.patterns for x in result.sizes] == [0, 1, 1, 0]
	assert result.extension_graph.links == ((0, 1),)
	assert result.stopped == "no larger pattern has enough instances"
	# Without the step that leads there, only the initial pattern itself is found.
	kept = mine(
		data,
		max_size=3,
		initial_patterns=[large, small],
		filter=lambda c: c.size != 1,
		**ALL,
	)
	assert [x.patterns for x in kept.sizes] == [0, 0, 1, 0]


@pytest.mark.parametrize("search", SEARCHES)
def test_a_filter_sees_each_pattern_once(search):
	seen = []

	def keep(candidate):
		seen.append(canonical_graph(candidate.graph))
		return candidate.graph.num_vertices != 3

	initial = [path(n) for n in (2, 3, 4)]
	result = mine(
		cycle(9), max_size=5, initial_patterns=initial, search=search, filter=keep
	)
	assert result.complete
	assert len(seen) == len(set(seen))
	assert max(g.num_vertices for g in seen) == 4


@pytest.mark.parametrize("search", SEARCHES)
def test_a_large_pattern_in_a_large_graph(search):
	data = complete(7)
	result = mine(
		data, initial_patterns=cycle(3), max_size=4, min_instances=2, search=search
	)
	assert result.sizes[:4] == ((0, 0), (0, 0), (0, 0), (1, 35))
	assert sum(x.patterns for x in result.sizes) == 1  # 8 vertices are too many
	m = Miner(data, initial_patterns=cycle(3), search=search)
	if search in ONE_AT_A_TIME:
		assert m.count_next() == 35
		m.step()
		assert m.size == 3
	else:
		for size in range(3):
			assert m.count_next() == (35 if size == 3 else 0)
			m.step()
			assert m.size == size and not m.finished
		assert m.count_next() == 35


@pytest.mark.parametrize("search", SEARCHES)
def test_too_few_instances(search):
	data = undirected(6, [(0, 1), (1, 2), (2, 0), (3, 4)])
	for pattern in (cycle(3), cycle(4)):
		result = mine(data, initial_patterns=pattern, search=search)
		assert result.complete and not result.patterns
		assert result.stopped == "no initial pattern has enough instances"
	lonely = undirected(2, [(0, 1)], [0, 1])
	result = mine(lonely, initial_patterns=Graph(1, vertex_labels=[1]), search=search)
	assert result.stopped == "no initial pattern has enough instances"
	assert result.sizes == ((0, 0),)


def test_a_vertex_grows_edges():
	"""Everything around the hubs, but not the edges elsewhere."""
	hub, leaf = 1, 0
	stars = [(5 * i, 5 * i + j) for i in range(3) for j in range(1, 5)]
	labels = [leaf if v % 5 else hub for v in range(15)] + [leaf] * 4
	data = undirected(19, [*stars, (15, 16), (17, 18)], labels)
	result = mine(data, initial_patterns=Graph(1, vertex_labels=[hub]), **ALL)
	assert [canonical_graph(p.graph) for p in result.extension_graph.patterns] == [
		canonical_graph(
			undirected(k + 1, [(0, i) for i in range(1, k + 1)], [hub] + [leaf] * k)
		)
		for k in range(5)
	]
	assert result.extension_graph.links == ((0, 1), (1, 2), (2, 3), (3, 4))


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_memory_limits(search, monkeypatch):
	monkeypatch.setattr(miner, "MAX_INSTANCES", 30)
	result = mine(complete(7), initial_patterns=cycle(3), search=search)
	assert result.stopped == "the initial patterns have more than 30 instances"
	result = mine(complete(7), initial_patterns=cycle(3))
	assert result.stopped == "size 3 may have more than 30 instances"
	assert result.largest_size == 2


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
@pytest.mark.parametrize("initial", [None, [cycle(3), star(3), star(2)]])
@pytest.mark.parametrize("after", range(1, 5))
def test_resuming_a_search_that_stopped_in_its_first_step(
	tmp_path, search, initial, after
):
	data = Graph(
		6,
		[UndirectedEdge(x) for x in combinations(range(6), 2)],
		None if initial else [0, 0, 1, 1, 2, 2],
	)
	how = {
		"max_size": 3,
		"search": search,
		"min_instances": 1,
		"initial_patterns": initial,
	}
	left = after

	def watch(status):
		nonlocal left
		left -= 1
		if not left:
			status.stop()

	result = mine(data, output=tmp_path / "run", watch=watch, **how)
	assert not result.complete
	assert sum(x.patterns for x in result.sizes) == min(after, 4 if initial else after)
	result = resume(tmp_path / "run")
	assert result.complete
	assert result.sizes == mine(data, **how).sizes


# -- arguments ------------------------------------------------------------------------


def test_labels_are_matched_by_name():
	def named_graph(labels, names):
		maps = LabelMaps(vertex=LabelMap(names))
		return Dataset(path_of(labels), maps)

	data = named_graph([0, 1, 0, 1], ["a", "b"])
	other = named_graph([1, 0], ["b", "a"])
	same = mine(data, initial_patterns=path_of([0, 1]), min_instances=1)
	assert mine(data, initial_patterns=other, min_instances=1) == same
	with pytest.raises(MiningError, match="no vertex label named 'c'"):
		mine(data, initial_patterns=named_graph([0, 1], ["b", "c"]))


def test_a_larger_graph_type():
	data = cycle(6)
	t = GraphType(directedness=Directedness.MIXED, multi=True)
	result = mine(data, graph_type=t, initial_patterns=path(2), max_size=2)
	assert result.complete
	result = mine(
		undirected(6, [(0, 1), (2, 3), (4, 5)]),
		graph_type=GraphType(vertex_labeling=Labeling.SINGLE),
		initial_patterns=(g for g in [undirected(2, [(0, 1)])]),
	)
	assert result.sizes[1] == (1, 3)


@pytest.mark.parametrize(
	("initial", "why"),
	[
		([], "initial_patterns has no pattern"),
		("x", "the initial pattern must be a Graph, got 'x'"),
		(7, "the initial pattern must be a Graph, got 7"),
		([cycle(3), None], "initial pattern 1 must be a Graph, got None"),
		(Graph(2), "the initial pattern must be connected"),
		(
			[cycle(3), undirected(4, [(0, 1), (2, 3)])],
			"initial pattern 1 must be connected",
		),
		(
			undirected(2, [(0, 1)], [0, 0]),
			"the initial pattern does not fit the data: vertex label 0 is outside",
		),
		(
			Graph(2, [DirectedEdge([0], [1])]),
			"the initial pattern does not fit the data: .* directed",
		),
		(cycle(5), "an initial pattern has size 5, so max_size must be at least that"),
	],
)
def test_bad_initial_patterns(initial, why):
	with pytest.raises(MiningError, match=why):
		mine(complete(5), initial_patterns=initial, max_size=4)


def test_an_unlabeled_pattern_does_not_fit_labeled_data():
	with pytest.raises(MiningError, match="does not fit the data"):
		mine(path_of([0, 0, 0]), initial_patterns=undirected(2, [(0, 1)]))


def test_resume_checks_the_size(tmp_path):
	def watch(status):
		status.stop()

	mine(cycle(9), initial_patterns=path(4), output=tmp_path / "run", watch=watch)
	with pytest.raises(MiningError, match="an initial pattern has size 3"):
		resume(tmp_path / "run", max_size=2)
	assert resume(tmp_path / "run", max_size=3).sizes[3] == (1, 9)


def test_a_changed_file(tmp_path):
	mine(cycle(9), initial_patterns=cycle(9), min_instances=1, output=tmp_path / "run")
	path = tmp_path / "run" / "initial.itgm"
	assert check_run(tmp_path / "run") == []
	path.write_text(path.read_text().replace("u 0 1", "u 0 2"))
	(problem,) = check_run(tmp_path / "run")
	assert "initial.itgm or the settings in run.txt changed after the run" in problem


def test_connected_graphs_and_sizes():
	assert is_connected(Graph(1)) and is_connected(cycle(4)) and is_connected(star(5))
	assert not is_connected(Graph(2))
	assert not is_connected(undirected(5, [(0, 1), (1, 2), (3, 4)]))
	assert is_connected(Graph(3, [UndirectedEdge([0, 1, 2])]))
	labeled = Graph(
		2, [UndirectedEdge([0, 1], [0, 1, 2])], [[0, 1], [1]], Alphabets(2, 3, 0)
	)
	assert pattern_size(labeled) == 1 + 2 + 1
	assert pattern_size(Graph(1)) == 0 and pattern_size(cycle(4)) == 4

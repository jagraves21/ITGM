"""Tests for src/itgm/mining/joined.py, and for mining a collection of graphs."""

from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Dataset, Graph, UndirectedEdge
from itgm.codes import COUNT_CODES, CodeConfig, canonical_graph
from itgm.compression import (
	Mode,
	collection_score,
	find_in_collection,
	select_in_collection,
)
from itgm.errors import GraphError, MiningError
from itgm.mining import mine
from itgm.mining.duplicates import CHECKS
from itgm.mining.joined import Joined
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.scoring import CollectionScorer
from itgm.mining.settings import BEAM, ONE_AT_A_TIME
from itgm.mining.store import InstanceList
from tests.itgm.mining.helpers import (
	brute_force,
	cycle,
	mining_collections,
	mining_graphs,
	most_disjoint,
	star,
	undirected,
)
from tests.itgm.mining.test_miner import lay, size_of
from tests.strategies import pull_apart

pytestmark = pytest.mark.usefixtures("each_backend")

EVERYTHING = {"top_k": 1000, "max_size": 3}


def expected_patterns(data, max_size, minimum, graphs, mode):
	"""``(score, size, canonical graph, instances, graph support)`` of every pattern, by
	brute force in each graph and exact selection."""
	found = [brute_force(g, max_size, vertices=True) for g in data]
	out = []
	for key in {key for x in found for key in x}:
		mine_ = [x.get(key, {}) for x in found]
		support = sum(map(bool, mine_))
		disjoint = sum(
			most_disjoint([frozenset(used) for _, used, _ in x.values()]) for x in mine_
		)
		if support < graphs or disjoint < minimum:
			continue
		graph = next(sub for x in mine_ for sub, _, _ in x.values())
		lists = [[lay(graph, *y) for y in x.values()] for x in mine_]
		s = select_in_collection(data, graph, lists, mode, method="exact")
		score = collection_score(data, graph, s.instances, s.compressed, mode)
		count = sum(map(len, mine_))
		out.append((score.total, size_of(graph), key, count, support))
	return Counter(out)


def summary(result):
	return Counter(
		(p.mdl, p.size, canonical_graph(p.graph), p.num_instances, p.num_graphs)
		for p in result.patterns
	)


@settings(max_examples=60)
@given(
	mining_collections(), st.integers(1, 3), st.integers(1, 2), st.sampled_from(Mode)
)
def test_mining_finds_what_a_brute_force_search_finds(data, minimum, graphs, mode):
	result = mine(
		data,
		min_instances=minimum,
		min_graphs=graphs,
		mode=mode,
		selection="exact",
		importance=lambda c: -c.mdl,  # to see those that save no bits too
		**EVERYTHING,
	)
	assert summary(result) == expected_patterns(data, 3, minimum, graphs, mode)
	assert [(p.mdl, p.size) for p in result.patterns] == sorted(
		(p.mdl, p.size) for p in result.patterns
	)


@settings(max_examples=60)
@given(
	mining_collections(),
	st.sampled_from(["greedy", "swaps", "auto"]),
	st.sampled_from(Mode),
	st.booleans(),
	st.sampled_from(COUNT_CODES),
)
def test_scores_are_those_of_the_compression_functions(
	data, method, mode, theoretical, count_code
):
	config = CodeConfig(count_code=count_code)
	how = {"mode": mode, "config": config, "theoretical": theoretical}
	seen = []
	mine(
		data,
		selection=method,
		filter=lambda c: seen.append((c, c.data_length)) or True,
		max_size=3,
		**how,
	)
	for c, length in seen:
		found = find_in_collection(data, c.graph)
		assert sum(map(len, found)) >= c.num_instances
		s = select_in_collection(data, c.graph, found, method=method, **how)
		assert length == pytest.approx(s.length, abs=1e-6)
		assert c.optimal == s.optimal
		assert c.num_graphs == sum(map(bool, found))
		score = collection_score(data, c.graph, c.instances_by_graph, **how)
		assert c.pattern_length == score.pattern
		assert c.uncompressed == pytest.approx(score.uncompressed)
		if len(s.compressed) == sum(map(bool, c.instances_by_graph)):
			assert length == pytest.approx(score.data, abs=1e-6)


@settings(max_examples=40)
@given(mining_graphs(max_vertices=7, max_edges=8), st.sampled_from(Mode))
def test_a_collection_of_one_graph_is_that_graph(data, mode):
	one, alone = (
		mine(Dataset([data]), max_size=3, mode=mode),
		mine(data, max_size=3, mode=mode),
	)
	assert one == alone
	assert all(p.num_graphs == 1 for p in one.patterns)
	assert all(p.instances_by_graph == (p.instances,) for p in one.patterns)


@settings(max_examples=40)
@given(mining_collections(), st.data())
def test_the_order_of_the_graphs_does_not_matter(data, draw):
	order = draw.draw(st.permutations(range(len(data))))
	other = Dataset([data[i] for i in order])
	how = {"selection": "exact", "importance": lambda c: -c.mdl, **EVERYTHING}
	assert summary(mine(data, **how)) == summary(mine(other, **how))


@settings(max_examples=40)
@given(mining_collections(), st.sampled_from(Mode), st.integers(1, 2))
def test_every_setting_gives_the_same_patterns(data, mode, graphs):
	results = [
		mine(
			data,
			max_size=4,
			mode=mode,
			min_graphs=graphs,
			duplicates=d,
			automorphisms=a,
		)
		for d in CHECKS
		for a in AUTOMORPHISMS
	]
	assert all(summary(x) == summary(results[0]) for x in results)
	assert all(x.sizes == results[0].sizes for x in results)


@settings(max_examples=40)
@given(mining_collections(), st.sampled_from([BEAM, *ONE_AT_A_TIME]))
def test_every_search_finds_the_same_when_nothing_is_left_out(data, search):
	how = {"min_graphs": 2, "extension_graph": True, **EVERYTHING}
	if search == BEAM:
		how["beam_width"] = 1000
	ours, theirs = (
		mine(data, search=search, **how),
		mine(data, **{k: v for k, v in how.items() if k != "beam_width"}),
	)
	assert summary(ours) == summary(theirs)
	assert ours.sizes == theirs.sizes
	assert all(p.num_graphs >= 2 for p in ours.extension_graph.patterns)


# -- the graph support and the instances ---------------------------------------------


TRIANGLES = Dataset([cycle(3), star(3), cycle(3), undirected(4, [(0, 1)]), cycle(3)])


def test_instances_have_the_numbers_of_their_graphs():
	result = mine(
		TRIANGLES,
		min_instances=1,
		min_graphs=3,
		max_size=3,
		top_k=100,
		importance=lambda c: c.size,
		save_instances="all",
	)
	best = result.patterns[0]
	assert best.graph.num_vertices == 3
	assert (best.num_instances, best.num_graphs) == (3, 3)
	every = result.instances_by_graph(best.id)
	assert [len(x) for x in every] == [1, 0, 1, 0, 1]
	assert all(max(x[0].vertices) == 2 for x in every if x)
	assert [min(x.vertices) for x in result.instances(best.id)] == [0, 7, 14]
	assert sum(map(len, best.instances_by_graph)) == len(best.instances)


def test_one_instance_in_each_of_two_graphs_is_two():
	data = Dataset([cycle(3), cycle(3)])
	ids = [p.size for p in mine(data, max_size=3, importance=lambda c: 1).patterns]
	assert max(ids) == 3
	(only,) = [
		p
		for p in mine(data, max_size=3, importance=lambda c: 1).patterns
		if p.size == 3
	]
	assert (only.num_instances, only.num_graphs) == (2, 2)
	assert not mine(cycle(3), max_size=3).patterns


@pytest.mark.parametrize("minimum, found", [(3, True), (4, True), (5, False)])
def test_disjoint_instances_add_up_over_the_graphs(minimum, found):
	"""Paths of two edges: at most one in each star, and two in the path of six."""
	path = undirected(6, [(i, i + 1) for i in range(5)])
	data = Dataset([star(4), path, star(4)])
	result = mine(data, min_instances=minimum, max_size=2, importance=lambda c: c.size)
	assert (result.patterns[0].size == 2) == found


def test_a_scorer_lists_graphs_without_instances_when_that_is_shorter():
	"""With nearly every graph on the list, it is shorter to list all of them."""
	edge = undirected(2, [(0, 1)])
	many = [*[cycle(3)] * 60, Graph(1), *[cycle(3)] * 60]
	few = [*[cycle(3)] * 3, *[edge] * 60]
	for graphs in (many, few):
		data = Dataset(graphs)
		found = find_in_collection(data, cycle(3))
		joined = Joined(data)
		rows = [
			(*x.vertices, *x.edges)
			for i, xs in enumerate(found)
			for x in joined.join(i, xs)
		]
		for mode in Mode:
			for theoretical in (False, True):
				ours = CollectionScorer(data, mode, theoretical=theoretical).select(
					cycle(3), InstanceList(3, 3, rows)
				)
				theirs = select_in_collection(
					data,
					cycle(3),
					found,
					mode,
					theoretical=theoretical,
					method="greedy",
				)
				assert ours.length == pytest.approx(theirs.length, abs=1e-6)
				assert joined.split(ours.instances) == theirs.instances


@given(mining_collections())
def test_a_joined_graph_has_every_graph(data):
	joined = Joined(data)
	assert Joined.of(joined) is joined
	home = [i for i, g in enumerate(data) for _ in range(g.num_vertices)]
	graphs, _ = pull_apart(joined.graph, home)
	assert graphs == list(data)
	assert [g.edges for g in graphs] == [g.edges for g in data]
	assert joined.graph.minimal_type() == data.minimal_type()


# -- arguments ------------------------------------------------------------------------


def test_the_graphs_must_be_labeled_alike():
	labeled = Graph(2, [UndirectedEdge([0, 1])], [0, 0])
	plain = Graph(2, [UndirectedEdge([0, 1])], alphabets=labeled.alphabets)
	with pytest.raises(GraphError, match="vertices of graph 0 are labeled, but"):
		mine(Dataset([labeled, plain]))


def test_min_graphs_must_make_sense():
	with pytest.raises(MiningError, match="min_graphs must be an int >= 1"):
		mine(TRIANGLES, min_graphs=0)
	with pytest.raises(MiningError, match="is 6, but the data has 5 graphs"):
		mine(TRIANGLES, min_graphs=6)
	with pytest.raises(MiningError, match="is 2, but the data has 1 graph$"):
		mine(cycle(3), min_graphs=2)


def test_an_initial_pattern_can_occur_in_any_graph():
	result = mine(
		TRIANGLES, initial_patterns=cycle(3), max_size=3, importance=lambda c: c.size
	)
	assert [(p.num_instances, p.num_graphs) for p in result.patterns] == [(3, 3)]
	with pytest.raises(MiningError, match="does not fit the data"):
		mine(TRIANGLES, initial_patterns=Graph(1, (), [0]))

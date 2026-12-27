"""Tests for src/itgm/compression/find.py."""

from itertools import combinations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, Labeling, Part, UndirectedEdge
from itgm.compression import (
	Instance,
	check_instances,
	complete_instance,
	find_instances,
)
from itgm.compression.find import count_distinct
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import (
	choice_example,
	hypergraph_example,
	multi_labeled_example,
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.itgm.compression.test_select import all_instances
from tests.strategies import compression_cases


def undirected(n, *pairs):
	return Graph(n, [UndirectedEdge(p) for p in pairs])


def elements(x):
	return frozenset(x.vertices), frozenset(x.edges)


def expected(data, pattern):
	"""What find_instances must return, by trying every map."""
	t = data.minimal_type()
	ways = []
	for x in all_instances(data, pattern):
		try:
			check_instances(data, pattern, [x], t)
		except CompressionError:
			continue
		ways.append(x)
	ways.sort(key=lambda x: (x.vertices, x.edges))
	if any(t.labeling(p) is Labeling.MULTI for p in Part):
		return ways
	first = {}
	for x in ways:
		first.setdefault(elements(x), x)
	return list(first.values())


@settings(max_examples=300, deadline=None)
@given(compression_cases())
def test_finds_exactly_what_brute_force_finds(case):
	data, pattern, planted = case
	found = find_instances(data, pattern)
	assert found == expected(data, pattern)
	assert {elements(x) for x in planted} <= {elements(x) for x in found}
	assert count_distinct(found) == len({elements(x) for x in found})


def test_thesis_examples():
	found = find_instances(thesis_data(), thesis_pattern())
	assert found == [
		thesis_instances()[0],
		Instance([4, 5, 2, 3], [6, 5, 7, 4]),
		thesis_instances()[1],
	]
	for data, pattern, instances in (
		choice_example(),
		hypergraph_example(),
		multi_labeled_example(),
	):
		found = find_instances(data, pattern)
		assert {elements(x) for x in instances} <= {elements(x) for x in found}


def test_a_symmetric_pattern_is_found_once():
	k4 = undirected(4, (0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))
	triangle = undirected(3, (0, 1), (1, 2), (0, 2))
	found = find_instances(k4, triangle)
	assert [x.vertices for x in found] == [(0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)]


def test_a_very_symmetric_pattern_is_quick_to_find():
	star = undirected(15, *[(0, x) for x in range(1, 15)])
	leaves = undirected(13, *[(0, x) for x in range(1, 13)])  # fits in 12! ways each
	found = find_instances(star, leaves)
	assert [x.vertices for x in found] == [
		(0, *xs) for xs in combinations(range(1, 15), 12)
	]
	assert all(x.edges == tuple(v - 1 for v in x.vertices[1:]) for x in found)
	k9 = undirected(9, *combinations(range(9), 2))
	k8 = undirected(8, *combinations(range(8), 2))
	assert [x.vertices for x in find_instances(k9, k8)] == [*combinations(range(9), 8)]


def test_symmetric_hyperedges_and_loops():
	triples = undirected(6, (0, 1, 2), (2, 3, 4), (1, 4, 5), (3,))
	pattern = undirected(5, (0, 1, 2), (2, 3, 4))
	assert [x.vertices for x in find_instances(triples, pattern)] == [
		(0, 1, 2, 3, 4),
		(0, 2, 1, 4, 5),
		(1, 5, 4, 2, 3),
	]
	looped = undirected(3, (0, 1, 2), (2,))
	assert [x.vertices for x in find_instances(triples, looped)] == [(2, 4, 3)]


def test_parallel_edges():
	three = undirected(2, (0, 1), (0, 1), (0, 1))
	two = undirected(2, (0, 1), (0, 1))
	assert [x.edges for x in find_instances(three, two)] == [(0, 1), (0, 2), (1, 2)]
	assert find_instances(two, three.as_type(three.minimal_type())) == []


def test_many_parallel_edges_are_not_permuted():
	many = undirected(2, *[(0, 1)] * 12)
	assert len(find_instances(many, many)) == 1
	assert complete_instance(many, many, [0, 1]).edges == tuple(range(12))


def test_multi_labeled_data_keeps_every_way():
	alphabets = Alphabets(3, 0, 0)
	data = Graph(2, [UndirectedEdge((0, 1))], [{0, 1}, {0}], alphabets)
	pattern = Graph(2, [UndirectedEdge((0, 1))], [0, 0], alphabets)
	found = find_instances(data, pattern)
	assert [x.vertices for x in found] == [(0, 1), (1, 0)]
	assert count_distinct(found) == 1


def test_a_pattern_without_edges_or_with_separate_parts():
	data = undirected(4, (0, 1), (2, 3))
	assert len(find_instances(data, undirected(1))) == 4
	assert find_instances(data, data) == [Instance([0, 1, 2, 3], [0, 1])]


def test_direction_matters():
	data = Graph(3, [DirectedEdge(0, 1), DirectedEdge(1, 2)])
	pattern = Graph(2, [DirectedEdge(1, 0)])
	assert [x.vertices for x in find_instances(data, pattern)] == [(1, 0), (2, 1)]


def test_a_long_pattern_does_not_hit_the_recursion_limit():
	edges = [UndirectedEdge((i, i + 1)) for i in range(1499)]
	path = Graph(1500, edges, [0] + [1] * 1499)
	assert len(find_instances(path, path)) == 1


def test_limit():
	data = undirected(4, (0, 1), (1, 2), (2, 3))
	edge = undirected(2, (0, 1))
	assert len(find_instances(data, edge, limit=3)) == 3
	assert len(find_instances(data, edge, limit=None)) == 3
	with pytest.raises(CompressionError, match="more than 2 instances"):
		find_instances(data, edge, limit=2)
	for bad in (-1, True, 1.5):
		with pytest.raises(CompressionError, match="limit must be"):
			find_instances(data, edge, limit=bad)


def test_bad_arguments():
	edge = undirected(2, (0, 1))
	with pytest.raises(CompressionError, match="data must be a Graph"):
		find_instances("x", edge)
	with pytest.raises(CompressionError, match="pattern must be a Graph"):
		find_instances(edge, "x")
	with pytest.raises(CompressionError, match="does not fit the data type"):
		find_instances(edge, Graph(2, [DirectedEdge(0, 1)]))


@settings(deadline=None)
@given(compression_cases(), st.data())
def test_complete_instance(case, draw):
	"""It gives the instance when only one choice of edges fits."""
	data, pattern, planted = case
	x = draw.draw(st.sampled_from(planted))
	same = [y for y in find_instances(data, pattern) if y.vertices == x.vertices]
	multi = any(data.minimal_type().labeling(p) is Labeling.MULTI for p in Part)
	if multi and len(same) > 1:
		with pytest.raises(CompressionError, match="more than one choice"):
			complete_instance(data, pattern, x.vertices)
		return
	try:
		y = complete_instance(data, pattern, x.vertices)
	except CompressionError as exc:
		assert "more than one choice" in str(exc)
		sets = {
			elements(y)
			for y in all_instances(data, pattern)
			if y.vertices == x.vertices
		}
		assert len(sets) > 1
	else:
		assert elements(y) == elements(x)


def test_complete_instance_errors():
	data = undirected(3, (0, 1), (0, 1), (1, 2))
	edge = undirected(2, (0, 1))
	with pytest.raises(CompressionError, match="more than one choice"):
		complete_instance(data, edge, [0, 1])
	with pytest.raises(CompressionError, match="no edge of the data matches"):
		complete_instance(data, edge, [0, 2])
	with pytest.raises(CompressionError, match="3 vertices are given"):
		complete_instance(data, edge, [0, 1, 2])
	with pytest.raises(CompressionError, match="too few parallel edges"):
		complete_instance(data, undirected(2, (0, 1), (0, 1)), [1, 2])

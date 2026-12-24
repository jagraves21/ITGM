"""Tests for src/itgm/mining/extend.py."""

import random
from math import comb

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.codes import canonical_graph
from itgm.compression import check_instances, find_instances
from itgm.errors import MiningError
from itgm.mining.duplicates import CanonicalCheck
from itgm.mining.extend import Extender
from itgm.mining.places import canonical_generators, edge_generators
from tests.itgm.mining.helpers import (
	bipartite,
	brute_force,
	complete,
	cycle,
	single_label_graphs,
	star,
	undirected,
)


def grow(data, max_size, lookup=False):
	"""Every pattern with 1 to ``max_size`` edges and its instance list."""
	x = Extender(data)
	level = [(g, found, edge_generators(g)) for g, found in x.single_edges()]
	out = [(g, found) for g, found, _ in level]
	for _ in range(max_size - 1):
		check, new = CanonicalCheck(), []
		total = 0
		for graph, instances, generators in level:
			total += x.count(instances)
			for extension in x.extensions(graph, instances, generators):
				if not check.add(extension.graph):
					continue
				found = extension.collect()
				generators_new = (
					extension.lookup_generators(found)
					if lookup
					else canonical_generators(extension.graph)
				)
				new.append((extension.graph, found, generators_new))
		size = sum(len(found) for _, found, _ in new)
		steps = new[0][0].num_edges() if new else 0
		assert size <= total <= size * steps
		level = new
		out += [(g, found) for g, found, _ in new]
	return out


def edge_sets(instances):
	return {frozenset(x.edges) for x in instances}


@settings(max_examples=150)
@given(single_label_graphs(), st.booleans())
def test_every_pattern_with_every_instance(data, lookup):
	found = grow(data, 4, lookup)
	forms = [canonical_graph(g) for g, _ in found]
	assert len(set(forms)) == len(forms)
	expected = brute_force(data, 4)
	assert {f: edge_sets(x) for f, (_, x) in zip(forms, found, strict=True)} == expected
	t = data.minimal_type()
	for graph, instances in found:
		assert len(edge_sets(instances)) == len(instances)
		keys = [sorted(x.edges) for x in instances]
		assert keys == sorted(keys)
		for x in instances:
			check_instances(data, graph, [x], t)


@given(single_label_graphs())
def test_the_source_of_automorphisms_does_not_change_the_patterns(data):
	ours, theirs = grow(data, 4), grow(data, 4, lookup=True)
	assert [g.edges for g, _ in ours] == [g.edges for g, _ in theirs]
	assert [edge_sets(x) for _, x in ours] == [edge_sets(x) for _, x in theirs]


@pytest.mark.parametrize("lookup", [False, True])
def test_symmetric_data(lookup):
	"""The number of instances of each pattern is known."""

	def counts(data, size):
		return [
			(g.num_vertices, len(x))
			for g, x in grow(data, size, lookup)
			if g.num_edges() == size
		]

	assert counts(star(10), 5) == [(6, comb(10, 5))]
	assert counts(cycle(9), 6) == [(7, 9)]
	assert counts(cycle(6), 6) == [(6, 1)]
	# Stars, paths and triangles.
	assert sorted(counts(complete(6), 3)) == [(3, 20), (4, 60), (4, 180)]
	assert sorted(counts(bipartite(3, 3), 2)) == [(3, 18)]


@pytest.mark.parametrize("lookup", [False, True])
def test_a_star_with_many_leaves(lookup):
	"""Growing to 12 equal leaves would take 479,001,600 listed automorphisms."""
	graph, instances = grow(star(12), 12, lookup)[-1]
	assert graph.num_edges() == 12
	assert len(instances) == 1


def test_extending_one_place_alone_would_miss_an_instance():
	"""The path of the design's Theorem 2, with middle edge stored backwards."""
	data = undirected(4, [(0, 1), (2, 1), (2, 3)])
	path = grow(data, 2)[-1]
	assert [x.edges for x in path[1]] in ([(0, 1), (1, 2)], [(0, 1), (2, 1)])


def test_a_new_hyperedge_brings_in_several_vertices():
	data = Graph(
		6,
		[UndirectedEdge({0, 1}), DirectedEdge({1, 2, 3}, {3, 4, 5}, 0)],
		[0, 1, 0, 1, 1, 0],
	)
	graph, instances = grow(data, 2)[-1]
	assert graph.num_vertices == 6
	assert canonical_graph(graph) == canonical_graph(data)
	check_instances(data, graph, instances, data.minimal_type())


def test_single_vertices():
	data = undirected(4, [(0, 1)], [1, 0, 1, 1])
	found = [(g.vertex_labels, list(x)) for g, x in Extender(data).single_vertices()]
	assert [labels for labels, _ in found] == [({0},), ({1},)]
	assert [[x.vertices for x in xs] for _, xs in found] == [[(1,)], [(0,), (2,), (3,)]]


def test_multi_labeled_data_is_refused():
	with pytest.raises(MiningError, match="multi-labeled"):
		Extender(undirected(2, [(0, 1)], [{0, 1}, 0]))


@pytest.mark.parametrize("lookup", [False, True])
@pytest.mark.parametrize("labels", [1, 3])
def test_larger_graphs_agree_with_instance_finding(labels, lookup):
	"""Growing a pattern and searching the data for it give the same instances."""
	r = random.Random(labels)
	n = 40
	pairs = sorted({tuple(sorted(r.sample(range(n), 2))) for _ in range(60)})
	edges = [
		DirectedEdge(*pair) if i % 3 == 0 else UndirectedEdge(pair)
		for i, pair in enumerate(pairs)
	]
	data = Graph(n, edges, [r.randrange(labels) for _ in range(n)])
	found = grow(data, 4, lookup)
	assert len({canonical_graph(g) for g, _ in found}) == len(found)
	for graph, instances in found:
		assert edge_sets(instances) == edge_sets(find_instances(data, graph))

"""Tests for src/itgm/mining/extend.py."""

import random
from math import comb

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, UndirectedEdge
from itgm.codes import canonical_graph
from itgm.compression import check_instances, find_instances
from itgm.mining.duplicates import CanonicalCheck
from itgm.mining.extend import Extender, Parent
from itgm.mining.places import canonical_generators, edge_generators
from tests.itgm.mining.helpers import (
	bipartite,
	brute_force,
	complete,
	cycle,
	identities,
	mining_graphs,
	multi_label_graphs,
	star,
	undirected,
)


def grow(data, max_size, lookup=False, vertices=False):
	"""Every pattern of size 1 to ``max_size`` that has edges, and its instance list.
	With ``vertices``, those without edges and size 0 too."""
	x = Extender(data)
	level = []
	if vertices:
		level = [(g, found, edge_generators(g)) for g, found in x.single_vertices()]
	out = [(g, found) for g, found, _ in level]
	for size in range(1, max_size + 1):
		check, new = CanonicalCheck(), []
		total = x.count_edges() if size == 1 else 0
		for graph, instances, generators in level:
			total += x.count(graph, instances)
			for extension in x.extensions(Parent(x, graph, instances, generators)):
				if check.find(extension) is not None:
					continue
				found = extension.collect()
				check.add(extension, found)
				assert extension.one_key() in keys(x, extension.graph, found)
				generators_new = (
					extension.lookup_generators(found)
					if lookup
					else canonical_generators(extension.graph)
				)
				new.append((extension.graph, found, generators_new))
		if size == 1:
			new += [(g, found, edge_generators(g)) for g, found in x.single_edges()]
		steps = sum(len(found) for _, found, _ in new)
		assert steps <= total <= steps * (size + 1)
		level = new
		out += [(g, found) for g, found, _ in new]
	return out


def keys(x, graph, instances):
	return [x.key(graph, *row) for row in instances.rows()]


def edge_sets(instances):
	return {frozenset(x.edges) for x in instances}


def check_against_brute_force(data, max_size, lookup):
	found = grow(data, max_size, lookup, vertices=True)
	forms = [canonical_graph(g) for g, _ in found]
	assert len(set(forms)) == len(forms)
	expected = brute_force(data, max_size, vertices=True)
	assert {f: identities(g, x) for f, (g, x) in zip(forms, found, strict=True)} == {
		f: set(x) for f, x in expected.items()
	}
	t, x = data.minimal_type(), Extender(data)
	every = []
	for graph, instances in found:
		assert len(identities(graph, instances)) == len(instances)
		mine = keys(x, graph, instances)
		assert mine == sorted(mine)
		every += mine
		for instance in instances:
			check_instances(data, graph, [instance], t)
	assert len(set(every)) == len(every)


@settings(max_examples=150)
@given(mining_graphs(), st.booleans())
def test_every_pattern_with_every_instance(data, lookup):
	check_against_brute_force(data, 4, lookup)


@settings(max_examples=150)
@given(multi_label_graphs(), st.booleans())
def test_every_pattern_with_every_instance_in_multi_labeled_data(data, lookup):
	check_against_brute_force(data, 3, lookup)


@given(st.one_of(mining_graphs(), multi_label_graphs()))
def test_the_source_of_automorphisms_does_not_change_the_patterns(data):
	ours, theirs = grow(data, 3), grow(data, 3, lookup=True)
	assert [(g.edges, g.vertex_labels) for g, _ in ours] == [
		(g.edges, g.vertex_labels) for g, _ in theirs
	]
	assert [identities(*x) for x in ours] == [identities(*x) for x in theirs]


@given(multi_label_graphs())
def test_undoing_a_step(data):
	"""Undoing gives exactly the instances that are one step smaller, and each step
	leads back to the place it came from."""
	x = Extender(data)
	found = grow(data, 3, vertices=True)
	parents = [Parent(x, g, instances, []) for g, instances in found]
	where = {key: (p, i) for p in parents for key, i in p.lookup.items()}
	for graph, instances in found:
		size = sum(len(e.labels or [0]) for e in graph.edges)
		size += sum(len(labels or [0]) - 1 for labels in graph.vertex_labels)
		for vertices, edges in instances.rows():
			back = [r for r in x.undo(graph, vertices, edges) if r[0] in where]
			assert len({rest for rest, _ in back}) == len(back)
			assert back or size <= 1
			for rest, step in back:
				parent, i = where[rest]
				place = parent.place_of(step, i)
				(extension,) = (q for q in x.extensions(parent) if q.place == place)
				assert canonical_graph(extension.graph) == canonical_graph(graph)


def test_labels_are_added_one_at_a_time():
	data = Graph(2, [UndirectedEdge({0, 1}, {0, 1})], [{0, 1}, {0}], Alphabets(2, 2, 0))
	found = grow(data, 3, vertices=True)
	assert [sum(x[0].num_edges() == k for x in found) for k in (0, 1)] == [3, 9]
	largest = found[-1][0]
	assert canonical_graph(largest) == canonical_graph(data)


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

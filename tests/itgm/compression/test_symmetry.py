"""Tests for src/itgm/compression/symmetry.py."""

import random
from collections import Counter
from itertools import combinations, permutations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.codes.canonical import relabel
from itgm.codes.permutations import inverse
from itgm.compression.symmetry import first_way, twins
from tests.strategies import graphs


def undirected(*edges):
	return Graph(max(map(max, edges)) + 1, [UndirectedEdge(e) for e in edges])


def is_automorphism(g, a):
	return relabel(g, inverse(a), range(g.num_edges())) == g


def automorphisms(g):
	return [a for a in permutations(range(g.num_vertices)) if is_automorphism(g, a)]


def swap(n, x, y):
	a = list(range(n))
	a[x], a[y] = y, x
	return a


def check(g, seed=0):
	"""The conditions choose the first of the ways that each embedding stands for, and
	the twins are the pairs that can be swapped."""
	n = g.num_vertices
	pairs = first_way(g)
	group = automorphisms(g)
	rng = random.Random(seed)
	for _ in range(5):
		f = rng.sample(range(2 * n), n)
		ways = [tuple(f[y] for y in a) for a in group]
		met = [w for w in ways if all(w[x] < w[y] for x, y in pairs)]
		assert met == [min(ways)]
	alike = {frozenset(p) for xs in twins(g) for p in combinations(xs, 2)}
	assert alike == {
		frozenset((x, y))
		for x, y in combinations(range(n), 2)
		if is_automorphism(g, swap(n, x, y))
	}


@settings(max_examples=300, deadline=None)
@given(graphs(max_vertices=6), st.integers(0, 100))
def test_exactly_the_first_way_meets_the_conditions(g, seed):
	check(g, seed)


@pytest.mark.parametrize(
	"g",
	[
		undirected(*((0, x) for x in range(1, 6))),
		undirected(*((x, 5) for x in range(5))),
		undirected(*combinations(range(5), 2)),
		undirected(*((x, (x + 1) % 6) for x in range(6))),
		undirected(*((x, y) for x in range(3) for y in (3, 4, 5))),
		undirected((0, 1), (1, 2), (0, 3), (3, 4), (0, 5), (5, 6)),
		undirected((0, 1), (2, 3), (4, 5)),
		undirected((0, 1, 2), (2, 3, 4)),
		undirected((0, 1), (0, 1), (2, 3), (2, 3)),
		Graph(6, [DirectedEdge(x, (x + 1) % 6) for x in range(6)]),
		Graph(6, [DirectedEdge({0, 1, 2}, {3, 4}), UndirectedEdge(5)]),
		Graph(6),
	],
	ids=[
		*("star", "star, center last", "clique", "cycle", "bipartite", "spider"),
		*("separate edges", "hyperedges", "parallel edges", "directed cycle"),
		*("directed hyperedge", "no edges"),
	],
)
def test_symmetric_graphs(g):
	check(g)


def test_large_symmetric_patterns_are_fast():
	n = 200
	star = undirected(*((0, x) for x in range(1, n)))
	assert first_way(star) == [(x, x + 1) for x in range(1, n - 1)]
	clique = undirected(*combinations(range(25), 2))
	assert first_way(clique) == [(x, x + 1) for x in range(24)]
	path = undirected(*((x, x + 1) for x in range(n)))
	assert Counter(first_way(path)) == {(0, n): 1}

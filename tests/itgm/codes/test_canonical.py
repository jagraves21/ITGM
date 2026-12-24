"""Tests for src/itgm/codes/canonical.py."""

import random
from itertools import permutations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, UndirectedEdge
from itgm.codes.canonical import (
	CANONICAL_FORMS,
	automorphism_generators,
	canonical_graph,
	canonical_order,
	is_isomorphic,
	lexmin_order,
	order_key,
	relabel,
)
from itgm.errors import CodeError
from tests.strategies import graphs


def brute_force_key(g: Graph) -> tuple:
	"""The smallest order key over every vertex and column order."""
	und, dire = g.undirected_edges(), g.directed_edges()
	return min(
		order_key(g, vs, (*us, *ds))
		for vs in permutations(range(g.num_vertices))
		for us in permutations(und)
		for ds in permutations(dire)
	)


def shuffled(g: Graph, seed: int) -> Graph:
	rng = random.Random(seed)
	vs = list(range(g.num_vertices))
	es = list(range(len(g.edges)))
	rng.shuffle(vs)
	rng.shuffle(es)
	return relabel(g, vs, es)


def brute_force_isomorphic(g: Graph, h: Graph) -> bool:
	if g.num_vertices != h.num_vertices or len(g.edges) != len(h.edges):
		return False
	target = Graph(g.num_vertices, h.edges, h.vertex_labels)
	for vs in permutations(range(g.num_vertices)):
		moved = relabel(g, vs, range(len(g.edges)))
		if Graph(g.num_vertices, moved.edges, moved.vertex_labels) == target:
			return True
	return False


@given(graphs(max_vertices=5, max_edges=4))
def test_lexmin_matches_brute_force(g):
	assert order_key(g, *lexmin_order(g)) == brute_force_key(g)


@pytest.mark.parametrize("form", CANONICAL_FORMS)
@given(graphs(max_vertices=6, max_edges=8), st.integers(0, 2**32))
def test_invariant_under_relabeling(form, g, seed):
	h = shuffled(g, seed)
	assert canonical_graph(g, form) == canonical_graph(h, form)
	assert is_isomorphic(g, h)


@pytest.mark.parametrize("form", CANONICAL_FORMS)
@given(graphs(max_vertices=6, max_edges=8))
def test_canonical_graph_is_a_fixed_point(form, g):
	c = canonical_graph(g, form)
	assert canonical_graph(c, form) == c


@given(graphs(max_vertices=4, max_edges=3), graphs(max_vertices=4, max_edges=3))
def test_is_isomorphic_matches_brute_force(g, h):
	assert is_isomorphic(g, h) == brute_force_isomorphic(g, h)


def test_unknown_form():
	with pytest.raises(CodeError):
		canonical_order(Graph(1), "nauty")


def test_not_isomorphic():
	path = Graph(3, [UndirectedEdge({0, 1}), UndirectedEdge({1, 2})])
	other = Graph(3, [UndirectedEdge({0, 1}), UndirectedEdge({0, 1})])
	assert not is_isomorphic(path, other)
	labeled = Graph(
		3, [UndirectedEdge({0, 1}), UndirectedEdge({1, 2})], [0, 1, 0], Alphabets(2)
	)
	relabeled = Graph(
		3, [UndirectedEdge({0, 1}), UndirectedEdge({1, 2})], [1, 0, 0], Alphabets(2)
	)
	assert not is_isomorphic(labeled, relabeled)
	assert not is_isomorphic(path, Graph(2, [UndirectedEdge({0, 1})]))


def test_directed_loop_cell_sorts_last():
	# Vertex 0 has a directed loop; vertex 1 only a head. The +-1 cell sorts after
	# +1, so the loop vertex's row comes last.
	g = Graph(2, [DirectedEdge({0}, {0, 1})])
	vs, es = canonical_order(g, "lexmin")
	assert vs == (1, 0)


def test_lexmin_on_symmetric_graph():
	# K_6 has 720 automorphisms; the lexmin search still finishes.
	edges = [UndirectedEdge({u, v}) for u in range(6) for v in range(u + 1, 6)]
	g = Graph(6, edges)
	assert canonical_graph(g, "lexmin") == canonical_graph(shuffled(g, 1), "lexmin")
	assert canonical_graph(Graph(12), "lexmin") == Graph(12)


def test_refined_scales():
	# Symmetric and sparse graphs that the lexmin search cannot handle quickly.
	k12 = Graph(12, [UndirectedEdge({u, v}) for u in range(12) for v in range(u)])
	assert canonical_graph(k12) == canonical_graph(shuffled(k12, 2))
	rng = random.Random(1)
	sparse = Graph(
		200, [UndirectedEdge(set(rng.sample(range(200), 2))) for _ in range(400)]
	)
	assert canonical_graph(sparse) == canonical_graph(shuffled(sparse, 3))
	petersen = [(i, (i + 1) % 5) for i in range(5)]
	petersen += [(i, i + 5) for i in range(5)]
	petersen += [(5 + i, 5 + (i + 2) % 5) for i in range(5)]
	g = Graph(10, [UndirectedEdge(set(e)) for e in petersen])
	assert canonical_graph(g) == canonical_graph(shuffled(g, 4))


@given(graphs())
def test_automorphism_generators_are_automorphisms(g):
	for a in automorphism_generators(g):
		assert sorted(a) == list(range(g.num_vertices))
		order = sorted(range(g.num_vertices), key=a.__getitem__)
		assert relabel(g, order, range(g.num_edges())) == g

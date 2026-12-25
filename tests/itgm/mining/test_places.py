"""Tests for src/itgm/mining/places.py."""

from itertools import permutations
from math import factorial

import pytest
from hypothesis import given, settings

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.codes import canonical_order
from itgm.codes.canonical import relabel
from itgm.mining.places import (
	canonical_generators,
	compose,
	edge_ends,
	edge_generators,
	inverse,
	lookup_generators,
	move_place,
	orbit,
	reduced,
	stabilizer,
)
from tests.itgm.mining.helpers import (
	bipartite,
	complete,
	cycle,
	edge_subgraph,
	is_connected,
	mining_graphs,
	star,
	undirected,
)


def is_automorphism(g, a):
	order = inverse(a)
	return relabel(g, order, range(g.num_edges())) == g


def brute_force(g):
	n = g.num_vertices
	return {a for a in permutations(range(n)) if is_automorphism(g, a)}


def group(generators, n):
	"""Every member of the group."""
	return set(orbit(tuple(range(n)), generators, n, lambda x, a: compose(a, x)))


def order(generators, n):
	"""How many members the group has, without listing them."""
	total = 1
	for x in range(n):
		reached = orbit(x, generators, n, lambda x, a: a[x])
		total *= len(reached)
		generators = stabilizer(reached, generators, n, lambda x, a: a[x])
	assert not generators
	return total


def from_lookups(g):
	"""Generators of the automorphisms of ``g`` as the miner finds them: one edge at
	a time, each time looking up the graph without one edge."""
	m = g.num_edges()
	kinds = [(type(e), e.labels) for e in g.edges]
	steps = [0]
	while len(steps) < m:
		steps.append(
			next(e for e in range(m) if e not in steps and is_connected(g, [*steps, e]))
		)
	# Grow p, with vertex x of p at names[x] in g.
	p, names = edge_subgraph(g, steps[:1])
	generators = edge_generators(p)
	for k in range(2, m + 1):
		chosen = steps[:k]
		n = p.num_vertices

		def read(e, names):
			at = {v: x for x, v in enumerate(names)}
			ends = edge_ends(g.edges[e])
			new = sorted(
				(role, tuple(g.vertex_labels[v]), v) for v, role in ends if v not in at
			)
			inside = tuple(sorted((at[v], role) for v, role in ends if v in at))
			outside = tuple((role, label) for role, label, _ in new)
			kind = kinds.index((type(g.edges[e]), g.edges[e].labels))
			return (kind, inside, outside), [v for *_, v in new]

		place, new = read(chosen[-1], names)
		reached = orbit(place, generators, n, move_place)
		others = []
		for e in chosen[:-1]:
			rest = [x for x in chosen if x != e]
			if not is_connected(g, rest):
				continue
			q, used = edge_subgraph(g, rest)
			(a, ea), (b, eb) = canonical_order(p), canonical_order(q)
			if relabel(p, a, ea) != relabel(q, b, eb):
				continue
			names_q = [used[b[i]] for i in inverse(a)]
			where, outside = read(e, names_q)
			others.append((where, names_q, outside))
		names = [*names, *new]
		generators = lookup_generators(place, reached, generators, n, names, others)
		sub, used = edge_subgraph(g, chosen)
		p = relabel(sub, [used.index(v) for v in names], range(k))
	return p, generators


@settings(max_examples=200)
@given(mining_graphs())
def test_canonical_generators_give_every_automorphism(g):
	found = canonical_generators(g)
	assert group(found, g.num_vertices) == brute_force(g)


@settings(max_examples=200)
@given(mining_graphs(connected=True))
def test_lookup_generators_give_every_automorphism(g):
	if not g.num_edges():
		return
	p, found = from_lookups(g)
	assert group(found, p.num_vertices) == brute_force(p)


HYPERFLOWER = Graph(13, [UndirectedEdge({0, 2 * i + 1, 2 * i + 2}) for i in range(6)])
PARALLEL = undirected(4, [(0, 1)] * 3 + [(1, 2)] * 3 + [(2, 3)] * 3)
BIG_EDGE = Graph(12, [DirectedEdge(range(5), range(4, 12))])


@pytest.mark.parametrize(
	"g, expected",
	[
		(star(10), factorial(10)),
		(star(16), factorial(16)),
		(cycle(12), 24),
		(complete(6), factorial(6)),
		(bipartite(4, 4), 2 * factorial(4) ** 2),
		(bipartite(3, 5), factorial(3) * factorial(5)),
		(HYPERFLOWER, factorial(6) * 2**6),
		(PARALLEL, 2),
		(BIG_EDGE, factorial(4) * factorial(7)),
	],
	ids=[
		"star10",
		"star16",
		"C12",
		"K6",
		"K4,4",
		"K3,5",
		"flower",
		"parallel",
		"hyper",
	],
)
def test_very_symmetric_patterns(g, expected):
	n = g.num_vertices
	for p, found in ((g, canonical_generators(g)), from_lookups(g)):
		assert len(found) <= n * (n - 1) // 2
		assert all(is_automorphism(p, a) for a in found)
		assert order(found, n) == expected


def test_equal_components_can_be_swapped():
	g = undirected(6, [(0, 1), (2, 3), (4, 5)])
	assert order(canonical_generators(g), 6) == 48


def test_edge_generators():
	loop = Graph(1, [UndirectedEdge(0)])
	assert edge_generators(loop) == []
	assert edge_generators(undirected(2, [(0, 1)])) == [(1, 0)]
	assert edge_generators(undirected(2, [(0, 1)], [0, 1])) == []
	assert edge_generators(Graph(2, [DirectedEdge(0, 1)])) == []
	assert edge_generators(Graph(3, [DirectedEdge({0, 1}, 2)])) == [(1, 0, 2)]


def test_reduced_keeps_the_group_with_few_generators():
	everything = list(permutations(range(5)))
	kept = reduced(everything, 5)
	assert len(kept) == 10
	assert group(kept, 5) == set(everything)
	assert reduced([(0, 1, 2)], 3) == []

"""Shared helpers for the compression tests: the thesis's Chapter 7 graphs."""

from itgm import Alphabets, DirectedEdge, Graph, GraphBuilder, UndirectedEdge
from itgm.compression import Instance

VERTICES = "abcdefghijk"
ALPHA, BETA, GAMMA = 0, 1, 2
SIGMA, TAU, OMEGA = 0, 1, 2


def thesis_data():
	"""The labeled mixed multigraph M of the thesis's Examples 7.1 and 7.4."""
	b = GraphBuilder(Alphabets(3, 1, 3))
	for label in [ALPHA, BETA, GAMMA, ALPHA, ALPHA, BETA, GAMMA, ALPHA, BETA, GAMMA]:
		b.add_vertex(label)
	b.add_vertex(ALPHA)
	v = VERTICES.index
	b.add_edge([v("a"), v("d")], 0)  # edge 0, labeled omega
	arcs = [
		("ab", SIGMA),
		("ac", SIGMA),
		("bd", TAU),
		("cd", TAU),
		("ec", SIGMA),
		("ef", SIGMA),
		("fd", TAU),
		("gh", OMEGA),
		("gi", OMEGA),
		("hi", SIGMA),
		("hj", SIGMA),
		("ik", TAU),
		("jk", TAU),
	]
	for (s, t), label in arcs:
		b.add_arc(v(s), v(t), label)
	return b.build()


def thesis_pattern():
	"""The pattern M' (vertices w, x, y, z)."""
	b = GraphBuilder(Alphabets(3, 1, 3))
	for label in [ALPHA, BETA, GAMMA, ALPHA]:
		b.add_vertex(label)
	for t, h, label in [(0, 1, SIGMA), (0, 2, SIGMA), (1, 3, TAU), (2, 3, TAU)]:
		b.add_arc(t, h, label)
	return b.build()


def thesis_instances():
	"""The instances M'_1 (on a, b, c, d) and M'_3 (on h, i, j, k)."""
	v = VERTICES.index
	return [
		Instance([v(c) for c in "abcd"], [1, 2, 3, 4]),
		Instance([v(c) for c in "hijk"], [10, 11, 12, 13]),
	]


def choice_example():
	"""Example 7.2: the data, the pattern (x, y, z) and its four instances."""
	alphabets = Alphabets(2, 0, 2)
	names = ["ba", "bc", "bd", "be", "ca", "ce", "cf", "de", "fe"]
	labels = [SIGMA, TAU, TAU, SIGMA, SIGMA, SIGMA, TAU, SIGMA, SIGMA]
	v = VERTICES.index
	data = Graph(
		6,
		[
			DirectedEdge(v(t), v(h), label)
			for (t, h), label in zip(names, labels, strict=True)
		],
		[ALPHA, BETA, BETA, BETA, ALPHA, BETA],
		alphabets,
	)
	pattern = Graph(
		3,
		[DirectedEdge(1, 0, SIGMA), DirectedEdge(1, 2, TAU), DirectedEdge(2, 0, SIGMA)],
		[ALPHA, BETA, BETA],
		alphabets,
	)
	instances = [
		Instance([v(x), v(y), v(z)], [names.index(e) for e in (y + x, y + z, z + x)])
		for x, y, z in ("abc", "ebc", "ebd", "ecf")
	]
	return data, pattern, instances


def hypergraph_example():
	"""Example 7.3: the hypergraph, the pattern (x, y, z) and its two instances."""
	alphabets = Alphabets(3, 3, 0)
	names = ["ab", "ac", "ad", "ae", "bc", "de", "ade"]
	labels = [TAU, TAU, TAU, TAU, SIGMA, SIGMA, OMEGA]
	v = VERTICES.index
	data = Graph(
		5,
		[
			UndirectedEdge({v(x) for x in name}, label)
			for name, label in zip(names, labels, strict=True)
		],
		[ALPHA, BETA, GAMMA, BETA, GAMMA],
		alphabets,
	)
	pattern = Graph(
		3,
		[
			UndirectedEdge({0, 1}, TAU),
			UndirectedEdge({0, 2}, TAU),
			UndirectedEdge({1, 2}, SIGMA),
		],
		[ALPHA, BETA, GAMMA],
		alphabets,
	)
	instances = [
		Instance([v(x), v(y), v(z)], [names.index(e) for e in (x + y, x + z, y + z)])
		for x, y, z in ("abc", "ade")
	]
	return data, pattern, instances


DELTA, PSI = 3, 2


def multi_labeled_example(ef=(TAU, PSI), more=()):
	"""Example 7.5: the data, the pattern (x, y, z) and its two instances.

	``ef`` is the label set of the arc ef and ``more`` lists extra arcs, for the
	graphs that the thesis's port labels cannot tell from the example.
	"""
	alphabets = Alphabets(4, 1, 3)
	a, b, c, d, e, f, g = range(7)
	data = Graph(
		7,
		[
			*(UndirectedEdge(s, 0) for s in ({a, g}, {a, c}, {d, g})),  # omega
			DirectedEdge(b, a, TAU),
			DirectedEdge(b, c, TAU),
			DirectedEdge(c, a, SIGMA),
			DirectedEdge(e, d, TAU),
			DirectedEdge(e, f, set(ef)),
			DirectedEdge(f, d, SIGMA),
			*more,
		],
		[{ALPHA}, {BETA}, {GAMMA, DELTA}, {ALPHA}, {BETA}, {GAMMA}, {DELTA}],
		alphabets,
	)
	pattern = Graph(
		3,
		[DirectedEdge(1, 0, TAU), DirectedEdge(1, 2, TAU), DirectedEdge(2, 0, SIGMA)],
		[ALPHA, BETA, GAMMA],
		alphabets,
	)
	instances = [Instance([a, b, c], [3, 4, 5]), Instance([d, e, f], [6, 7, 8])]
	return data, pattern, instances

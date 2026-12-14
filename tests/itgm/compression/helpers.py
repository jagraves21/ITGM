"""Shared helpers for the compression tests: the thesis's Example 7.3 graphs."""

from itgm import Alphabets, GraphBuilder
from itgm.compression import Instance

VERTICES = "abcdefghijk"
ALPHA, BETA, GAMMA = 0, 1, 2
SIGMA, TAU, OMEGA = 0, 1, 2


def thesis_data():
	"""The labeled mixed multigraph M of the thesis's Examples 7.1 and 7.3."""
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

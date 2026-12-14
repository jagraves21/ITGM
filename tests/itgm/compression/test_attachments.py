"""Tests for src/itgm/compression/attachments.py."""

from math import comb

import pytest

from itgm import Alphabets, Graph, GraphType, Labeling, Part, UndirectedEdge
from itgm.codes import BitReader, BitWriter
from itgm.compression import Attachments, Instance, Mode, Scheme, compress
from itgm.compression.attachments import (
	choices,
	decode_attachments,
	encode_attachments,
	end_sizes,
	extra_length,
	lam_vertices,
)
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)


def scheme(**flags) -> Scheme:
	return Scheme.of(Graph(4), GraphType(**flags), Alphabets(), Mode.LOSSLESS)


def test_end_sizes():
	# Simple graph: an end on a two-vertex edge has one pattern vertex.
	assert end_sizes(scheme(), Part.UNDIRECTED, 2) == (1, 1)
	# A loop on a Λ vertex came from an edge inside the instance.
	assert end_sizes(scheme(), Part.UNDIRECTED, 1) == (2, 2)
	assert end_sizes(scheme(loops=True), Part.UNDIRECTED, 1) == (1, 2)
	assert end_sizes(scheme(hyper=True), Part.UNDIRECTED, 3) == (1, 4)
	assert end_sizes(scheme(hyper=True), Part.UNDIRECTED, 1) == (2, 4)
	assert end_sizes(scheme(), Part.DIRECTED, 0) == (1, 1)
	assert end_sizes(scheme(hyper=True), Part.DIRECTED, 0) == (1, 4)
	one = Scheme.of(Graph(1), GraphType(), Alphabets(), Mode.LOSSLESS)
	assert end_sizes(one, Part.UNDIRECTED, 1) == (1, 1)


def test_choices():
	assert choices(4, 1, 1) == 4
	assert choices(4, 2, 2) == 6
	assert choices(4, 1, 4) == 15
	assert choices(5, 1, 2) == 5 + comb(5, 2)


def test_extra_length():
	t = GraphType(vertex_labeling=Labeling.MULTI, undirected_labeling=Labeling.MULTI)
	a = Alphabets(3, 4, 0)
	h = Graph(2, [UndirectedEdge({0, 1}, {0, 1})], [{0}, {1, 2}], a)
	s = Scheme.of(h, t, a)
	# One flag per element and instance.
	assert extra_length(s, [], 2, False) == 2 * 3
	# x lacks 2 labels: one extra label costs ceil(lg 2) + ceil(lg C(2, 1)).
	one = (frozenset({1}), frozenset(), frozenset())
	assert extra_length(s, [one], 2, False) == 2 * 3 + 1 + 1
	# The edge lacks 2 labels; both extra: ceil(lg 2) + ceil(lg C(2, 2)).
	both = (frozenset(), frozenset(), frozenset({2, 3}))
	assert extra_length(s, [both], 1, False) == 3 + 1 + 0
	assert extra_length(s, [both], 1, True) == pytest.approx(4.0)
	d, p = thesis_data(), thesis_pattern()
	assert extra_length(Scheme.of(p, d.minimal_type(), d.alphabets), [], 2, False) == 0


def test_extra_labels_round_trip():
	t = GraphType(vertex_labeling=Labeling.MULTI, undirected_labeling=Labeling.MULTI)
	a = Alphabets(5, 4, 0)
	h = Graph(2, [UndirectedEdge({0, 1}, {0})], [{0}, {1}], a)
	d = Graph(
		3,
		[UndirectedEdge({0, 1}, {0, 2, 3}), UndirectedEdge({1, 2}, {1})],
		[{0, 3, 4}, {1}, {2}],
		a,
	)
	c = compress(d, h, [Instance([0, 1], [0])], graph_type=t)
	w = BitWriter()
	encode_attachments(w, c.graph, c.attachments, c.scheme)
	assert decode_attachments(BitReader(w.bits()), c.graph, c.scheme) == c.attachments
	assert c.attachments.extra == {
		1: (frozenset({3, 4}), frozenset(), frozenset({2, 3}))
	}


def test_thesis_attachments():
	c = compress(thesis_data(), thesis_pattern(), thesis_instances())
	v1, v3 = 3, 4
	w, x, y, z = range(4)
	assert lam_vertices(c.graph, c.scheme) == [v1, v3]
	ends = dict(zip(c.graph.edges, c.attachments.ends, strict=True))
	by_edge = {}
	for e, sides in zip(c.graph.edges, c.attachments.ends, strict=True):
		by_edge.setdefault(e.sort_key(), []).append(sides)
	assert ends  # every edge has its ends
	loop = UndirectedEdge({v1}, 0).sort_key()
	assert by_edge[loop] == [((((v1, frozenset({w, z})),),))]
	g_v3 = (1, (2,), (v3,), (2,))
	assert sorted(by_edge[g_v3]) == [
		((), ((v3, frozenset({w})),)),
		((), ((v3, frozenset({x})),)),
	]
	assert c.attachments.extra == {}


def test_round_trip_through_bits():
	c = compress(thesis_data(), thesis_pattern(), thesis_instances())
	w = BitWriter()
	encode_attachments(w, c.graph, c.attachments, c.scheme)
	got = decode_attachments(BitReader(w.bits()), c.graph, c.scheme)
	assert got == c.attachments
	assert hash(got) == hash(c.attachments)


def test_renumbered():
	a = Attachments((((), ((5, frozenset({0})),)),), {5: (frozenset({1}),)})
	b = a.renumbered([5, 0], [0])
	assert b == Attachments((((), ((0, frozenset({0})),)),), {0: (frozenset({1}),)})


def test_bad_end_size():
	from itgm.compression.attachments import _index

	with pytest.raises(Exception, match="not allowed"):
		_index(frozenset({0, 1}), 4, 1, 1)

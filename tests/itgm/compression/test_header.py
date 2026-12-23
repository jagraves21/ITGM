"""Tests for src/itgm/compression/header.py, and for what it is for: the declared
type of the data must not change which pattern or instances score best."""

from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import (
	Alphabets,
	DirectedEdge,
	Directedness,
	Graph,
	GraphType,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.codes import is_isomorphic
from itgm.codes.bits import BitReader, BitWriter
from itgm.compression import (
	Instance,
	compress,
	compressed_length,
	decode_compressed,
	encode_compressed,
	mdl_score,
)
from itgm.compression.header import (
	content_type,
	decode_header,
	encode_header,
	header_length,
)
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases

LOSSLESS_MODES = ("lossless", "lossless-ports")
INVARIANT_MODES = ("non-collapsing", *LOSSLESS_MODES)


@st.composite
def wider_types(draw, t: GraphType) -> GraphType:
	"""A type that ``t`` is a restriction of."""
	return GraphType(
		directedness=draw(st.sampled_from([t.directedness, Directedness.MIXED])),
		**{
			f: getattr(t, f) or draw(st.booleans()) for f in ("hyper", "multi", "loops")
		},
		**{
			f: draw(st.sampled_from([x for x in Labeling if x >= getattr(t, f)]))
			for f in ("vertex_labeling", "undirected_labeling", "directed_labeling")
		},
	)


def without_unused_alphabets(g: Graph, t: GraphType) -> Graph:
	"""``g`` with no labels in the alphabets of ``t``'s unlabeled parts.

	Views promise constant offsets only for these: viewing an unlabeled part as
	labeled with a larger alphabet makes every element pay for it.
	"""
	sizes = {
		part.value: 0 if t.labeling(part) is Labeling.NONE else g.alphabets.size(part)
		for part in Part
	}
	return Graph(g.num_vertices, g.edges, g.vertex_labels, Alphabets(**sizes))


def single_edge_pattern(d: Graph, t: GraphType) -> tuple[Graph, list[Instance]]:
	"""The pattern that is a copy of ``d``'s first edge, and its instance."""
	e = d.edges[0]
	vs = sorted(e.all_vertices())
	new = {v: i for i, v in enumerate(vs)}
	if isinstance(e, UndirectedEdge):
		f = UndirectedEdge({new[v] for v in e.vertices}, e.labels)
	else:
		f = DirectedEdge({new[v] for v in e.tail}, {new[v] for v in e.head}, e.labels)
	h = Graph(len(vs), [f], [d.vertex_labels[v] for v in vs], d.alphabets)
	return h, [Instance(vs, [0])]


@settings(max_examples=200)
@given(compression_cases(max_instances=4), st.data())
def test_a_wider_type_changes_every_score_by_the_same_constant(case, data):
	d, h, instances = case
	t = d.minimal_type()
	d, h = without_unused_alphabets(d, t), without_unused_alphabets(h, t)
	wide = data.draw(wider_types(t))
	d2, h2 = d.as_type(wide), h.as_type(wide)
	# Any number of instances of the pattern, and another pattern altogether.
	choices = [(h, h2, instances[:k]) for k in range(len(instances) + 1)]
	if d.num_edges():
		(e, inst), (e2, _) = single_edge_pattern(d, t), single_edge_pattern(d2, wide)
		choices.append((e, e2, inst))
	for mode in INVARIANT_MODES:
		offsets = {
			mdl_score(d2, b, i, mode, wide).total - mdl_score(d, a, i, mode, t).total
			for a, b, i in choices
		}
		assert len(offsets) == 1, (mode, wide)


@pytest.mark.parametrize("mode", LOSSLESS_MODES)
@settings(max_examples=40)
@given(case=compression_cases(max_extra_edges=5), data=st.data())
def test_round_trip_under_a_wider_type(mode, case, data):
	d, h, instances = case
	wide = data.draw(wider_types(d.minimal_type()))
	d, h = d.as_type(wide), h.as_type(wide)
	c = compress(d, h, instances, mode, wide)
	bits = encode_compressed(c)
	assert len(bits) == compressed_length(d, h, instances, mode, wide)
	assert is_isomorphic(c.decompress(), d)
	assert is_isomorphic(decode_compressed(bits, h, wide, d.alphabets, mode=mode), d)


@pytest.mark.parametrize("mode", LOSSLESS_MODES)
def test_declared_hyperedges_cost_one_bit(mode):
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	t = d.minimal_type()
	base = compressed_length(d, h, inst, mode, t)
	assert compressed_length(d, h, inst, mode, replace(t, hyper=True)) == base + 1
	assert compressed_length(d, h, inst, mode, replace(t, multi=True)) == base


def test_header_is_empty_when_nothing_is_open():
	t = thesis_data().minimal_type()
	assert header_length(t, ports=False) == header_length(t, ports=True) == 0


def test_header_questions():
	t = GraphType.general()
	assert header_length(t, ports=False) == 5
	assert header_length(t, ports=True) == 6
	d = Graph(2, [DirectedEdge(0, 1, {0})], [{0, 1}, {0}], Alphabets(2, 1, 1))
	content = content_type(d, t)
	assert content == GraphType(
		directedness=Directedness.DIRECTED,
		multi=True,
		vertex_labeling=Labeling.MULTI,
		undirected_labeling=Labeling.SINGLE,
		directed_labeling=Labeling.SINGLE,
	)
	writer = BitWriter()
	encode_header(writer, t, content, ports=True)
	assert str(writer.bits()) == "001001"
	assert decode_header(BitReader("001001"), t, ports=True) == content
	# Without ports, nobody asks whether all edges are directed.
	assert decode_header(BitReader("00100"), t, ports=False) == replace(
		content, directedness=Directedness.MIXED
	)

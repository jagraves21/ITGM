"""Tests for src/itgm/compression/decompress.py."""

import pytest
from hypothesis import given, settings

from itgm import Graph
from itgm.codes import GraphCode, is_isomorphic
from itgm.codes.canonical import canonical_order, relabel
from itgm.compression import Attachments, compress, decompress
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases


def expected(d: Graph, c) -> Graph:
	return relabel(d, c.original_order, range(d.num_edges()))


@given(compression_cases())
def test_decompress_inverts_compress(case):
	d, h, instances = case
	c = compress(d, h, instances)
	assert c.decompress() == expected(d, c)


@given(compression_cases(simple=True))
def test_decompress_inverts_compress_on_simple_graphs(case):
	d, h, instances = case
	c = compress(d, h, instances)
	assert c.decompress() == expected(d, c)


@settings(max_examples=25)
@given(compression_cases(max_extra_edges=5))
def test_codeword_round_trip(case):
	"""Send the compressed graph's codeword; the receiver rebuilds the data."""
	d, h, instances = case
	c = compress(d, h, instances)
	code = GraphCode(c.graph_type, c.scheme.compressed_alphabets)
	received = code.decode(code.encode(c.graph))
	rebuilt = decompress(
		received,
		c.attachments.renumbered(*canonical_order(c.graph)),
		h,
		d.minimal_type(),
		d.alphabets,
	)
	assert is_isomorphic(rebuilt, d)


def test_thesis_round_trip():
	d, h = thesis_data(), thesis_pattern()
	c = compress(d, h, thesis_instances())
	rebuilt = decompress(c.graph, c.attachments, h, d.minimal_type(), d.alphabets)
	assert rebuilt == expected(d, c)


def test_malformed_input():
	d, h = thesis_data(), thesis_pattern()
	c = compress(d, h, thesis_instances())
	t, a = d.minimal_type(), d.alphabets
	g, att = c.graph, c.attachments

	def fails(graph, attachments, message):
		with pytest.raises(CompressionError, match=message):
			decompress(graph, attachments, h, t, a)

	fails("graph", att, "expected a Graph")
	fails(g, "ends", "expected Attachments")
	fails(g, Attachments(att.ends[1:], {}), "attachments for")
	ends = list(att.ends)
	loop = next(j for j, e in enumerate(g.edges) if e.is_loop)
	ends[loop] = ((),)
	fails(g, Attachments(tuple(ends), {}), "exactly its Λ vertices")
	ends[loop] = (((3, frozenset({9})),),)
	fails(g, Attachments(tuple(ends), {}), "bad pattern vertices")
	ends[loop] = ((), ())
	fails(g, Attachments(tuple(ends), {}), "one end")
	arc = next(j for j, e in enumerate(g.edges) if e.part.value == "directed")
	ends = list(att.ends)
	ends[arc] = ((),)
	fails(g, Attachments(tuple(ends), {}), "tail end and a head end")
	fails(g, Attachments(att.ends, {0: ()}), "not a Λ")

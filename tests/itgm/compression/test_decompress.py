"""Tests for src/itgm/compression/decompress.py."""

import pytest
from hypothesis import given, settings

from itgm import Graph, UndirectedEdge
from itgm.codes import GraphCode, is_isomorphic
from itgm.codes.canonical import relabel
from itgm.compression import compress, decompress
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
	rebuilt = decompress(received, h, d.minimal_type(), d.alphabets)
	assert is_isomorphic(rebuilt, d)


def test_thesis_round_trip():
	d, h = thesis_data(), thesis_pattern()
	c = compress(d, h, thesis_instances())
	assert decompress(c.graph, h, d.minimal_type(), d.alphabets) == expected(d, c)


def broken(c, vertex_labels=None, edges=None) -> Graph:
	g = c.graph
	return Graph(
		g.num_vertices,
		g.edges if edges is None else edges,
		g.vertex_labels if vertex_labels is None else vertex_labels,
		g.alphabets,
	)


def test_malformed_compressed_graphs():
	d, h = thesis_data(), thesis_pattern()
	c = compress(d, h, thesis_instances())
	t, a = d.minimal_type(), d.alphabets

	def fails(g, message):
		with pytest.raises(CompressionError, match=message):
			decompress(g, h, t, a)

	fails("graph", "expected a Graph")
	labels = list(c.graph.vertex_labels)
	labels[3] = frozenset({3, 0})
	fails(broken(c, vertex_labels=labels), "mixes")
	# An edge at a Λ vertex without a port.
	fails(broken(c, edges=[UndirectedEdge({3}, 0)]), "no port")
	# A port on an edge with no Λ vertex.
	fails(broken(c, edges=[UndirectedEdge({0}, {0, 1})]), "no Λ vertex")
	too_big = Graph(1, [], [{9}])
	fails(too_big, "too large")

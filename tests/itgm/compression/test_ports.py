"""Tests for src/itgm/compression/ports.py: the lossless-ports mode."""

from dataclasses import replace

import pytest
from hypothesis import given, settings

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
from itgm.codes import GraphStats, is_isomorphic
from itgm.codes.canonical import relabel
from itgm.compression import (
	Instance,
	Mode,
	Scheme,
	compress,
	compressed_length,
	compressed_stats,
	decode_compressed,
	decompress,
	encode_compressed,
)
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import (
	DELTA,
	OMEGA,
	PSI,
	SIGMA,
	TAU,
	multi_labeled_example,
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases

PORTS = Mode.LOSSLESS_PORTS


def edge_set(g: Graph) -> list[tuple]:
	return sorted(e.sort_key() for e in g.edges)


def expected(d: Graph, c) -> Graph:
	return relabel(d, c.original_order, range(d.num_edges()))


def undirected(n, edges, labels=None):
	return Graph(n, [UndirectedEdge(e) for e in edges], labels)


def test_thesis_layout():
	d, h = thesis_data(), thesis_pattern()
	s = Scheme.of(h, d.minimal_type(), d.alphabets, PORTS)
	# Vertices: alpha, beta, gamma, Λ, β. Undirected: omega, then 4 ports.
	# Directed: sigma, tau, omega, 4 tail ports, then 4 head ports.
	assert s.lam == 3 and s.ports.bridge == 4
	assert s.compressed_alphabets == Alphabets(5, 5, 11)
	t = s.compressed_type
	assert t.multi and t.loops
	assert t.undirected_labeling is t.directed_labeling is Labeling.MULTI
	assert s.ports.port(Part.DIRECTED, 2, head=True) == 9


def test_thesis_compression():
	"""Example 7.4, with separate tail and head ports for the arcs."""
	c = compress(thesis_data(), thesis_pattern(), thesis_instances(), PORTS)
	e, f, g, v1, v3 = range(5)
	w, x, y, z = range(4)
	port = 1  # undirected: omega, then ports w, x, y, z
	head = 7  # directed: sigma, tau, omega, four tail ports, then head ports
	assert edge_set(c.graph) == edge_set(
		Graph(
			5,
			[
				UndirectedEdge(v1, {0, port + w, port + z}),
				DirectedEdge(e, f, SIGMA),
				DirectedEdge(e, v1, {SIGMA, head + y}),
				DirectedEdge(f, v1, {TAU, head + z}),
				DirectedEdge(g, v3, {OMEGA, head + w}),
				DirectedEdge(g, v3, {OMEGA, head + x}),
			],
		)
	)
	assert c.attachments is None
	assert c.original_order == (4, 5, 6, 0, 1, 2, 3, 7, 8, 9, 10)
	assert c.decompress() == expected(thesis_data(), c)


def test_thesis_length():
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	assert compressed_length(d, h, inst, PORTS) == 114
	assert compressed_length(d, h, inst, PORTS) > compressed_length(d, h, inst)


def test_thesis_multi_labeled():
	"""Example 7.5 with the four fixes: c goes with its instance, and its delta
	and the psi of ef are loops that name what they were left over from."""
	d, h, instances = multi_labeled_example()
	c = compress(d, h, instances, PORTS)
	g, v1, v2 = range(3)
	x, z, yz = 0, 2, 1
	layout = c.scheme.ports
	port = layout.port
	host, copies = layout.copies
	assert host is Part.UNDIRECTED
	_, yz_label = layout.pattern_edge_index[yz]
	u = Part.UNDIRECTED
	assert c.graph.vertex_labels == ({DELTA}, {4}, {4})
	assert edge_set(c.graph) == edge_set(
		Graph(
			3,
			[
				UndirectedEdge({g, v1}, {0, port(u, x)}),
				UndirectedEdge({g, v2}, {0, port(u, x)}),
				UndirectedEdge(v1, {0, port(u, x), port(u, z)}),
				UndirectedEdge(v1, {copies + DELTA, port(u, z)}),
				DirectedEdge(v2, v2, {PSI, yz_label}),
			],
		)
	)
	assert c.decompress() == expected(d, c)


def test_thesis_multi_labeled_look_alikes():
	"""As printed, Example 7.5's loop {psi, y, z} on v2 also stands for a separate
	arc ef or fe labeled psi. With the fixes, the three graphs differ."""
	e, f = 4, 5
	results = []
	for case in (
		multi_labeled_example(),
		multi_labeled_example({TAU}, [DirectedEdge(e, f, PSI)]),
		multi_labeled_example({TAU}, [DirectedEdge(f, e, PSI)]),
	):
		# One type for all three, so that they share the same labels.
		d, h, instances = case
		t = multi_labeled_example()[0].minimal_type()
		c = compress(d, h, instances, PORTS, graph_type=replace(t, multi=True))
		assert c.decompress() == expected(d, c)
		results.append(tuple(edge_set(c.graph)))
	assert len(set(results)) == 3


def test_edge_between_instances_with_different_ports_uses_a_bridge():
	# Two copies of the edge x-y; an edge joins x of one to y of the other.
	d = undirected(4, [(0, 1), (2, 3), (0, 3)])
	h = undirected(2, [(0, 1)])
	inst = [Instance([0, 1], [0]), Instance([2, 3], [1])]
	c = compress(d, h, inst, PORTS)
	v1, v2, b = 0, 1, 2
	assert c.graph.vertex_labels == ({1}, {1}, {2})
	assert edge_set(c.graph) == edge_set(
		Graph(
			3,
			[
				UndirectedEdge(b, 0),
				UndirectedEdge({b, v1}, 1),  # port x
				UndirectedEdge({b, v2}, 2),  # port y
			],
		)
	)
	assert c.decompress() == expected(d, c)


def test_edges_at_a_bridge_are_in_instance_order():
	# As a set, {1, 8} lists 8 first, which is in the second instance.
	labels = [v % 2 for v in range(10)]
	d = undirected(10, [(0, 1), (8, 9), (1, 8)], labels)
	h = undirected(2, [(0, 1)], [0, 1])
	c = compress(d, h, [Instance([0, 1], [0]), Instance([8, 9], [1])], PORTS)
	v1, v2, b = 6, 7, 8
	assert c.vertex_map[1] == v1 and c.vertex_map[8] == v2
	assert [e.vertices for e in c.graph.edges] == [{b}, {b, v1}, {b, v2}]


def test_edge_between_instances_with_the_same_port_needs_no_bridge():
	d = undirected(4, [(0, 1), (2, 3), (0, 2)])
	h = undirected(2, [(0, 1)])
	c = compress(d, h, [Instance([0, 1], [0]), Instance([2, 3], [1])], PORTS)
	assert c.graph.num_vertices == 2
	assert edge_set(c.graph) == edge_set(Graph(2, [UndirectedEdge({0, 1}, {0, 1})]))
	assert c.decompress() == expected(d, c)


def test_arc_inside_an_instance_keeps_its_direction():
	h = Graph(2, [DirectedEdge(0, 1)])
	there = Graph(2, [DirectedEdge(0, 1), DirectedEdge(0, 1)])
	back = Graph(2, [DirectedEdge(0, 1), DirectedEdge(1, 0)])
	a = compress(there, h, [Instance([0, 1], [0])], PORTS)
	b = compress(back, h, [Instance([0, 1], [0])], PORTS)
	assert a.graph != b.graph
	assert a.decompress() == there and b.decompress() == back


def test_extra_edge_labels_differ_from_a_parallel_edge():
	t = GraphType(
		directedness=Directedness.DIRECTED, multi=True, directed_labeling=Labeling.MULTI
	)
	a = Alphabets(0, 0, 2)
	h = Graph(2, [DirectedEdge(0, 1, {0})], alphabets=a)
	merged = Graph(2, [DirectedEdge(0, 1, {0, 1})], alphabets=a)
	parallel = Graph(2, [DirectedEdge(0, 1, {0}), DirectedEdge(0, 1, {1})], alphabets=a)
	m = compress(merged, h, [Instance([0, 1], [0])], PORTS, graph_type=t)
	p = compress(parallel, h, [Instance([0, 1], [0])], PORTS, graph_type=t)
	assert m.graph != p.graph
	assert m.decompress() == merged and p.decompress() == parallel


def test_extra_vertex_labels():
	t = GraphType(vertex_labeling=Labeling.MULTI)
	d = Graph(3, [UndirectedEdge({0, 1})], [{0, 1}, {2}, {1}])
	h = Graph(2, [UndirectedEdge({0, 1})], [{0}, {2}], d.alphabets)
	c = compress(d, h, [Instance([0, 1], [0])], PORTS, graph_type=t)
	# One loop on the Λ vertex with a copy of label 1 and the port of x.
	(loop,) = c.graph.edges
	assert loop.is_loop and len(loop.labels) == 2
	assert c.decompress() == expected(d, c)


@given(compression_cases())
def test_decompress_inverts_compress(case):
	d, h, instances = case
	c = compress(d, h, instances, PORTS)
	c.graph.validate(c.graph_type)
	assert c.graph.alphabets == c.scheme.compressed_alphabets
	assert c.decompress() == expected(d, c)


@given(compression_cases(simple=True))
def test_decompress_inverts_compress_on_simple_graphs(case):
	d, h, instances = case
	c = compress(d, h, instances, PORTS)
	assert c.decompress() == expected(d, c)


@given(compression_cases())
def test_stats_match_the_compressed_graph(case):
	d, h, instances = case
	c = compress(d, h, instances, PORTS)
	stats, t = compressed_stats(d, h, instances, PORTS)
	assert stats == GraphStats.of(c.graph)
	assert t == c.graph_type


@settings(max_examples=25)
@given(compression_cases(max_extra_edges=5))
def test_codeword_round_trip(case):
	"""The receiver rebuilds the data from the compressed graph's codeword."""
	d, h, instances = case
	c = compress(d, h, instances, PORTS)
	bits = encode_compressed(c)
	assert len(bits) == compressed_length(d, h, instances, PORTS)
	rebuilt = decode_compressed(bits, h, d.minimal_type(), d.alphabets, mode=PORTS)
	assert is_isomorphic(rebuilt, d)


def test_decode_compressed_rejects_lossy_modes():
	d, h = thesis_data(), thesis_pattern()
	with pytest.raises(CompressionError, match="lossy"):
		decode_compressed("", h, d.minimal_type(), d.alphabets, mode="collapsing")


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
	c = compress(d, h, thesis_instances(), PORTS)
	t, a = d.minimal_type(), d.alphabets

	def fails(g, message):
		with pytest.raises(CompressionError, match=message):
			decompress(g, None, h, t, a)

	fails("graph", "expected a Graph")
	labels = list(c.graph.vertex_labels)
	labels[3] = frozenset({3, 0})
	fails(broken(c, vertex_labels=labels), "mixes")
	# An edge at a Λ vertex without a port.
	fails(broken(c, edges=[UndirectedEdge({3}, 0)]), "no port")
	# A port on an edge with no Λ vertex.
	fails(broken(c, edges=[UndirectedEdge({0}, {0, 1})]), "no Λ vertex")
	fails(Graph(1, [], [{9}]), "too large")

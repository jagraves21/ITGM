"""Tests for src/itgm/compression/compress.py."""

import pytest
from hypothesis import given

from itgm import (
	Alphabets,
	DirectedEdge,
	Directedness,
	Graph,
	GraphType,
	Labeling,
	UndirectedEdge,
)
from itgm.codes.canonical import relabel
from itgm.compression import Instance, Mode, compress
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import (
	OMEGA,
	SIGMA,
	TAU,
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases

LAM = 3  # the thesis example's Λ: after alpha, beta and gamma


def edge_set(g: Graph) -> list[tuple]:
	return sorted(e.sort_key() for e in g.edges)


def test_thesis_collapsing():
	"""Example 7.1, with loops dropped and parallel identical edges merged."""
	c = compress(thesis_data(), thesis_pattern(), thesis_instances(), "collapsing")
	e, f, g, v1, v3 = range(5)
	assert c.graph.vertex_labels == ({0}, {1}, {2}, {LAM}, {LAM})
	assert edge_set(c.graph) == edge_set(
		Graph(
			5,
			[
				DirectedEdge(e, f, SIGMA),
				DirectedEdge(e, v1, SIGMA),
				DirectedEdge(f, v1, TAU),
				DirectedEdge(g, v3, OMEGA),
			],
			[{0}, {1}, {2}, {LAM}, {LAM}],
		)
	)
	assert c.graph_type == GraphType(
		directedness=Directedness.MIXED,
		vertex_labeling=Labeling.SINGLE,
		undirected_labeling=Labeling.SINGLE,
		directed_labeling=Labeling.SINGLE,
	)
	assert c.vertex_map == (3, 3, 3, 3, 0, 1, 2, 4, 4, 4, 4)


def test_thesis_non_collapsing():
	"""Example 7.1 exactly: the loop on v1 and both arcs from g to v3 stay."""
	c = compress(thesis_data(), thesis_pattern(), thesis_instances(), "non-collapsing")
	e, f, g, v1, v3 = range(5)
	assert edge_set(c.graph) == edge_set(
		Graph(
			5,
			[
				UndirectedEdge(v1, 0),  # omega
				DirectedEdge(e, f, SIGMA),
				DirectedEdge(e, v1, SIGMA),
				DirectedEdge(f, v1, TAU),
				DirectedEdge(g, v3, OMEGA),
				DirectedEdge(g, v3, OMEGA),
			],
		)
	)
	assert c.graph_type.multi and c.graph_type.loops


def test_thesis_lossless():
	"""Example 7.3, with separate tail and head ports for the arcs."""
	c = compress(thesis_data(), thesis_pattern(), thesis_instances())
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
	assert c.original_order == (4, 5, 6, 0, 1, 2, 3, 7, 8, 9, 10)


def undirected(n, edges, labels=None):
	return Graph(n, [UndirectedEdge(e) for e in edges], labels)


def test_edge_between_instances_with_different_ports_uses_a_bridge():
	# Two copies of the edge x-y; an edge joins x of one to y of the other.
	d = undirected(4, [(0, 1), (2, 3), (0, 3)])
	h = undirected(2, [(0, 1)])
	inst = [Instance([0, 1], [0]), Instance([2, 3], [1])]
	c = compress(d, h, inst)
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
	assert c.decompress() == relabel(d, c.original_order, range(3))


def test_edge_between_instances_with_the_same_port_needs_no_bridge():
	d = undirected(4, [(0, 1), (2, 3), (0, 2)])
	h = undirected(2, [(0, 1)])
	c = compress(d, h, [Instance([0, 1], [0]), Instance([2, 3], [1])])
	assert c.graph.num_vertices == 2
	assert edge_set(c.graph) == edge_set(Graph(2, [UndirectedEdge({0, 1}, {0, 1})]))
	assert c.decompress() == relabel(d, c.original_order, range(3))


def test_arc_inside_an_instance_keeps_its_direction():
	h = Graph(2, [DirectedEdge(0, 1)])
	there = Graph(2, [DirectedEdge(0, 1), DirectedEdge(0, 1)])
	back = Graph(2, [DirectedEdge(0, 1), DirectedEdge(1, 0)])
	a = compress(there, h, [Instance([0, 1], [0])])
	b = compress(back, h, [Instance([0, 1], [0])])
	assert a.graph != b.graph
	assert a.decompress() == there and b.decompress() == back


def test_leftover_edge_labels_differ_from_a_parallel_edge():
	"""The thesis's loop {psi, y, z} would be the same in both graphs."""
	t = GraphType(
		directedness=Directedness.DIRECTED, multi=True, directed_labeling=Labeling.MULTI
	)
	a = Alphabets(0, 0, 2)
	h = Graph(2, [DirectedEdge(0, 1, {0})], alphabets=a)
	merged = Graph(2, [DirectedEdge(0, 1, {0, 1})], alphabets=a)
	parallel = Graph(2, [DirectedEdge(0, 1, {0}), DirectedEdge(0, 1, {1})], alphabets=a)
	m = compress(merged, h, [Instance([0, 1], [0])], graph_type=t)
	p = compress(parallel, h, [Instance([0, 1], [0])], graph_type=t)
	assert m.graph != p.graph
	assert m.decompress() == merged and p.decompress() == parallel


def test_leftover_vertex_labels():
	t = GraphType(vertex_labeling=Labeling.MULTI)
	d = Graph(3, [UndirectedEdge({0, 1})], [{0, 1}, {2}, {1}])
	h = Graph(2, [UndirectedEdge({0, 1})], [{0}, {2}], d.alphabets)
	c = compress(d, h, [Instance([0, 1], [0])], graph_type=t)
	# One loop on the Λ vertex with a copy of label 1 and the port of x.
	(loop,) = c.graph.edges
	assert loop.is_loop and len(loop.labels) == 2
	assert c.decompress() == relabel(d, c.original_order, range(1))


def test_collapsing_keeps_distinct_parallel_edges():
	"""A simple labeled graph becomes a multigraph only when labels differ."""
	a = Alphabets(0, 2, 0)
	d = Graph(
		3,
		[
			UndirectedEdge({0, 1}, 0),
			UndirectedEdge({2, 0}, 0),
			UndirectedEdge({2, 1}, 1),
		],
		alphabets=a,
	)
	h = Graph(2, [UndirectedEdge({0, 1}, 0)], alphabets=a)
	c = compress(d, h, [Instance([0, 1], [0])], "collapsing")
	assert c.graph.num_edges() == 2 and c.graph_type.multi
	same = Graph(
		3,
		[
			UndirectedEdge({0, 1}, 0),
			UndirectedEdge({2, 0}, 0),
			UndirectedEdge({2, 1}, 0),
		],
		alphabets=a,
	)
	c = compress(same, h, [Instance([0, 1], [0])], "collapsing")
	assert c.graph.num_edges() == 1 and not c.graph_type.multi


def test_bad_arguments():
	d, h = thesis_data(), thesis_pattern()
	with pytest.raises(CompressionError, match="data must be a Graph"):
		compress("D", h, [])
	with pytest.raises(CompressionError, match="graph_type must be"):
		compress(d, h, [], graph_type="mixed")
	with pytest.raises(CompressionError, match="does not fit graph_type"):
		compress(d, h, [], graph_type=GraphType())
	with pytest.raises(CompressionError, match="unknown"):
		compress(d, h, [], mode="strong")


def test_no_instances_changes_only_the_labels():
	d, h = thesis_data(), thesis_pattern()
	c = compress(d, h, [])
	assert c.graph.num_vertices == d.num_vertices
	assert c.decompress() == d


@given(compression_cases())
def test_compressed_graph_fits_its_type(case):
	d, h, instances = case
	for mode in Mode:
		c = compress(d, h, instances, mode)
		c.graph.validate(c.graph_type)
		assert c.graph.alphabets == c.scheme.compressed_alphabets
		k, p = len(instances), h.num_vertices
		assert c.graph.num_vertices >= d.num_vertices - k * p + k
		if mode is not Mode.LOSSLESS:
			assert c.graph.num_vertices == d.num_vertices - k * p + k
		if mode is Mode.NON_COLLAPSING:
			assert c.graph.num_edges() == d.num_edges() - k * h.num_edges()


@given(compression_cases(simple=True))
def test_collapsing_keeps_a_simple_type(case):
	d, h, instances = case
	c = compress(d, h, instances, "collapsing")
	t = d.minimal_type()
	assert not any(e.is_loop for e in c.graph.edges)
	keys = [e.sort_key() for e in c.graph.edges]
	assert len(set(keys)) == len(keys)
	assert c.graph_type.loops == t.loops and c.graph_type.hyper == t.hyper

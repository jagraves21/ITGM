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
	DELTA,
	OMEGA,
	PSI,
	SIGMA,
	TAU,
	choice_example,
	hypergraph_example,
	multi_labeled_example,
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
	"""Example 7.4: the non-collapsing graph, plus the attachments."""
	args = thesis_data(), thesis_pattern(), thesis_instances()
	c = compress(*args)
	assert c.graph == compress(*args, "non-collapsing").graph
	assert c.graph_type == compress(*args, "non-collapsing").graph_type
	assert c.attachments is not None
	assert c.original_order == (4, 5, 6, 0, 1, 2, 3, 7, 8, 9, 10)


def test_thesis_choice():
	"""Example 7.2: the four compressed graphs, with v last and Λ = 2."""
	d, h, instances = choice_example()
	s, t = SIGMA, TAU
	expected = [  # Figure 7.3, with the labels of d and e corrected in (b)
		([1, 0, 1], [(0, 1, s), (2, 1, s), (3, 0, t), *2 * [(3, 1, s)], (3, 2, t)]),
		([0, 1, 1], [(1, 3, s), (2, 3, s), *2 * [(3, 0, s)], (3, 1, t), (3, 2, t)]),
		(
			[0, 1, 1],
			[(1, 0, s), (1, 2, t), (1, 3, s), (2, 3, s), (3, 0, s), (3, 1, t)],
		),
		(
			[0, 1, 1],
			[(1, 0, s), (1, 2, t), (1, 3, s), (1, 3, t), (2, 3, s), (3, 0, s)],
		),
	]
	for instance, (labels, arcs) in zip(instances, expected, strict=True):
		c = compress(d, h, [instance], "non-collapsing")
		assert c.graph.vertex_labels == tuple({x} for x in [*labels, 2])
		assert edge_set(c.graph) == edge_set(
			Graph(4, [DirectedEdge(*arc) for arc in arcs])
		)
		lossless = compress(d, h, [instance])
		order = lossless.original_order
		assert lossless.decompress() == relabel(d, order, range(d.num_edges()))


def test_thesis_hypergraph():
	"""Example 7.3: compressing by abc keeps the hyperedge, by ade makes it a loop."""
	d, h, instances = hypergraph_example()
	for instance, omega in zip(instances, ({0, 1, 2}, {2}), strict=True):
		c = compress(d, h, [instance], "non-collapsing")
		assert c.graph.vertex_labels == ({1}, {2}, {3})
		assert edge_set(c.graph) == edge_set(
			Graph(
				3,
				[
					UndirectedEdge({0, 1}, SIGMA),
					UndirectedEdge({0, 2}, TAU),
					UndirectedEdge({1, 2}, TAU),
					UndirectedEdge(omega, OMEGA),
				],
			)
		)


def test_thesis_multi_labeled():
	"""Example 7.5: every edge at g goes to x, and delta and psi are left over."""
	d, h, instances = multi_labeled_example()
	c = compress(d, h, instances)
	g, v1, v2 = range(3)
	x, z = 0, 2
	assert c.graph.vertex_labels == ({DELTA}, {4}, {4})
	assert ends_of(c) == sorted(
		[
			(UndirectedEdge({g, v1}, 0).sort_key(), (((v1, frozenset({x})),),)),
			(UndirectedEdge({g, v2}, 0).sort_key(), (((v2, frozenset({x})),),)),
			(UndirectedEdge(v1, 0).sort_key(), (((v1, frozenset({x, z})),),)),
		]
	)
	none = frozenset()
	assert c.attachments.extra == {  # x, y, z, then yx, yz, zx
		v1: (none, none, frozenset({DELTA}), none, none, none),
		v2: (none, none, none, none, frozenset({PSI}), none),
	}
	assert c.decompress() == relabel(d, c.original_order, range(d.num_edges()))


def undirected(n, edges, labels=None):
	return Graph(n, [UndirectedEdge(e) for e in edges], labels)


def ends_of(c):
	return sorted(
		(e.sort_key(), sides)
		for e, sides in zip(c.graph.edges, c.attachments.ends, strict=True)
	)


def test_edges_between_instances():
	"""The ends say which instance had which pattern vertex: no ambiguity."""
	h = undirected(2, [(0, 1)])
	inst = [Instance([0, 1], [0]), Instance([2, 3], [1])]
	cross = undirected(4, [(0, 1), (2, 3), (0, 3)])  # x of one to y of the other
	same = undirected(4, [(0, 1), (2, 3), (0, 2)])  # x to x
	a, b = compress(cross, h, inst), compress(same, h, inst)
	assert a.graph == b.graph
	v1, v2 = 0, 1
	assert ends_of(a) == [
		((0, (v1, v2), (), ()), (((v1, frozenset({0})), (v2, frozenset({1}))),))
	]
	assert ends_of(b) == [
		((0, (v1, v2), (), ()), (((v1, frozenset({0})), (v2, frozenset({0}))),))
	]
	assert a.decompress() == relabel(cross, a.original_order, range(3))
	assert b.decompress() == relabel(same, b.original_order, range(3))


def test_arc_inside_an_instance_keeps_its_direction():
	h = Graph(2, [DirectedEdge(0, 1)])
	there = Graph(2, [DirectedEdge(0, 1), DirectedEdge(0, 1)])
	back = Graph(2, [DirectedEdge(0, 1), DirectedEdge(1, 0)])
	a = compress(there, h, [Instance([0, 1], [0])])
	b = compress(back, h, [Instance([0, 1], [0])])
	assert a.graph == b.graph and a.attachments != b.attachments
	assert a.decompress() == there and b.decompress() == back


def test_leftover_edge_labels_differ_from_a_parallel_edge():
	"""The thesis's loop {psi, y, z} would be the same in both graphs."""
	t = GraphType(
		directedness=Directedness.DIRECTED,
		multi=True,
		directed_labeling=Labeling.MULTI,
	)
	a = Alphabets(0, 0, 2)
	h = Graph(2, [DirectedEdge(0, 1, {0})], alphabets=a)
	merged = Graph(2, [DirectedEdge(0, 1, {0, 1})], alphabets=a)
	parallel = Graph(2, [DirectedEdge(0, 1, {0}), DirectedEdge(0, 1, {1})], alphabets=a)
	m = compress(merged, h, [Instance([0, 1], [0])], graph_type=t)
	p = compress(parallel, h, [Instance([0, 1], [0])], graph_type=t)
	assert m.graph != p.graph
	assert m.attachments.extra == {0: (frozenset(), frozenset(), frozenset({1}))}
	assert p.attachments.extra == {}
	assert m.decompress() == merged and p.decompress() == parallel


def test_leftover_vertex_labels():
	t = GraphType(vertex_labeling=Labeling.MULTI)
	d = Graph(3, [UndirectedEdge({0, 1})], [{0, 1}, {2}, {1}])
	h = Graph(2, [UndirectedEdge({0, 1})], [{0}, {2}], d.alphabets)
	c = compress(d, h, [Instance([0, 1], [0])], graph_type=t)
	assert c.graph.num_edges() == 0
	assert c.attachments.extra == {1: (frozenset({1}), frozenset(), frozenset())}
	assert c.decompress() == relabel(d, c.original_order, range(1))


def test_lossy_results_cannot_be_decompressed():
	c = compress(thesis_data(), thesis_pattern(), thesis_instances(), "collapsing")
	assert c.attachments is None
	with pytest.raises(CompressionError, match="lossy"):
		c.decompress()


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
		if mode is Mode.LOSSLESS_PORTS:  # bridges and extra-label loops
			continue
		k, p = len(instances), h.num_vertices
		assert c.graph.num_vertices == d.num_vertices - k * p + k
		if mode is not Mode.COLLAPSING:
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

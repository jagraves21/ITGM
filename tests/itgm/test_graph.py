"""Tests for src/itgm/graph.py."""

import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm.errors import GraphError, GraphTypeError
from itgm.graph import DirectedEdge, Graph, GraphBuilder, UndirectedEdge
from itgm.graph_type import Directedness, GraphType, Labeling
from itgm.labels import Alphabets, Part
from tests.strategies import graphs

D = Directedness
L = Labeling
GENERAL = GraphType.general()


def triangle(directed=False):
	b = GraphBuilder()
	b.add_vertices(3)
	for u, v in [(0, 1), (1, 2), (2, 0)]:
		if directed:
			b.add_arc(u, v)
		else:
			b.add_edge([u, v])
	return b.build()


class TestEdges:
	def test_undirected(self):
		e = UndirectedEdge([1, 0], labels=3)
		assert e.vertices == frozenset({0, 1})
		assert e.labels == frozenset({3})
		assert e.part is Part.UNDIRECTED
		assert not e.is_loop and not e.is_hyper
		assert UndirectedEdge(2).is_loop
		assert UndirectedEdge({0, 1, 2}).is_hyper

	def test_directed(self):
		e = DirectedEdge(0, [1, 2], labels=[4, 5])
		assert e.tail == frozenset({0})
		assert e.head == frozenset({1, 2})
		assert e.labels == frozenset({4, 5})
		assert e.part is Part.DIRECTED
		assert e.is_hyper and not e.is_loop
		assert e.all_vertices() == frozenset({0, 1, 2})

	def test_directed_loop_is_overlap(self):
		assert DirectedEdge(1, 1).is_loop
		assert DirectedEdge([0, 1], [1, 2]).is_loop
		assert not DirectedEdge([0, 1], [2, 3]).is_loop

	@pytest.mark.parametrize(
		"make",
		[
			lambda: UndirectedEdge([]),
			lambda: DirectedEdge([], 1),
			lambda: DirectedEdge(1, []),
			lambda: UndirectedEdge([-1]),
			lambda: UndirectedEdge([True]),
			lambda: UndirectedEdge("ab"),
			lambda: UndirectedEdge(1.5),
			lambda: UndirectedEdge([0], labels=[-2]),
		],
	)
	def test_rejects_bad_edges(self, make):
		with pytest.raises(GraphError):
			make()

	def test_frozen_and_hashable(self):
		e = UndirectedEdge([0, 1])
		with pytest.raises(AttributeError):
			e.vertices = frozenset()
		assert e == UndirectedEdge([1, 0])
		assert hash(e) == hash(UndirectedEdge([1, 0]))
		assert e != DirectedEdge(0, 1)

	def test_endpoint_key_ignores_labels(self):
		assert (
			UndirectedEdge(0, 1).endpoint_key() == UndirectedEdge(0, 2).endpoint_key()
		)
		assert UndirectedEdge(0, 1).sort_key() != UndirectedEdge(0, 2).sort_key()

	def test_repr(self):
		assert repr(UndirectedEdge([1, 0])) == "UndirectedEdge({0, 1})"
		assert repr(DirectedEdge(0, 1, 2)) == "DirectedEdge({0}, {1}, labels={2})"


class TestGraph:
	def test_basic(self):
		g = Graph(3, [UndirectedEdge([0, 1]), DirectedEdge(1, 2)])
		assert g.num_vertices == 3
		assert g.num_edges() == 2
		assert g.undirected_edges() == (0,)
		assert g.directed_edges() == (1,)
		assert g.incident_edges(1) == (0, 1)
		assert g.incident_edges(0) == (0,)
		assert g.vertex_labels == (frozenset(),) * 3
		assert g.alphabets == Alphabets(0, 0, 0)

	def test_single_vertex(self):
		g = Graph(1)
		assert g.num_edges() == 0
		assert g.minimal_type() == GraphType.simple()

	@pytest.mark.parametrize("n", [0, -1, 1.0, True])
	def test_needs_a_vertex(self, n):
		with pytest.raises(GraphError):
			Graph(n)

	def test_vertex_out_of_range(self):
		with pytest.raises(GraphError, match="vertex 3"):
			Graph(3, [UndirectedEdge([0, 3])])

	def test_not_an_edge(self):
		with pytest.raises(GraphError):
			Graph(2, [(0, 1)])

	def test_vertex_label_count(self):
		with pytest.raises(GraphError):
			Graph(2, vertex_labels=[0])

	def test_partial_labeling_rejected(self):
		with pytest.raises(GraphError, match="vertex labels"):
			Graph(2, vertex_labels=[0, None])
		with pytest.raises(GraphError, match="undirected labels"):
			Graph(2, [UndirectedEdge([0, 1], 0), UndirectedEdge([0, 1])])

	def test_parts_labeled_independently(self):
		g = Graph(2, [UndirectedEdge([0, 1], 0), DirectedEdge(0, 1)])
		t = g.minimal_type()
		assert t.undirected_labeling is L.SINGLE
		assert t.directed_labeling is L.NONE
		assert t.vertex_labeling is L.NONE

	def test_inferred_alphabets(self):
		g = Graph(
			2,
			[UndirectedEdge([0, 1], [0, 4]), DirectedEdge(0, 1, 2)],
			vertex_labels=[1, 0],
		)
		assert g.alphabets == Alphabets(2, 5, 3)

	def test_given_alphabets(self):
		g = Graph(2, vertex_labels=[1, 0], alphabets=Alphabets(10, 3, 0))
		assert g.alphabets == Alphabets(10, 3, 0)
		with pytest.raises(GraphError, match="outside the alphabet"):
			Graph(2, vertex_labels=[1, 0], alphabets=Alphabets(1, 0, 0))
		with pytest.raises(GraphError):
			Graph(1, alphabets=(1, 1, 1))

	def test_incident_edges_bad_vertex(self):
		with pytest.raises(GraphError):
			triangle().incident_edges(3)

	def test_repr(self):
		g = Graph(2, [UndirectedEdge([0, 1])], vertex_labels=[0, 1])
		assert repr(g) == (
			"Graph(num_vertices=2, edges=[UndirectedEdge({0, 1})], "
			"vertex_labels=[{0}, {1}])"
		)
		assert repr(Graph(1)) == "Graph(num_vertices=1)"


class TestEquality:
	def test_edge_order_does_not_matter(self):
		a = Graph(3, [UndirectedEdge([0, 1]), DirectedEdge(1, 2)])
		b = Graph(3, [DirectedEdge(1, 2), UndirectedEdge([1, 0])])
		assert a == b
		assert hash(a) == hash(b)

	def test_multiplicity_matters(self):
		a = Graph(2, [UndirectedEdge([0, 1])])
		b = Graph(2, [UndirectedEdge([0, 1])] * 2)
		assert a != b

	def test_labels_matter(self):
		a = Graph(2, [UndirectedEdge([0, 1], 0), UndirectedEdge([0, 1], 1)])
		b = Graph(2, [UndirectedEdge([0, 1], 1), UndirectedEdge([0, 1], 1)])
		assert a != b
		assert Graph(2, vertex_labels=[0, 1]) != Graph(2, vertex_labels=[1, 0])

	def test_vertex_numbering_matters(self):
		# Isomorphic but not equal.
		a = Graph(3, [UndirectedEdge([0, 1])])
		b = Graph(3, [UndirectedEdge([1, 2])])
		assert a != b

	def test_direction_matters(self):
		assert Graph(2, [DirectedEdge(0, 1)]) != Graph(2, [DirectedEdge(1, 0)])
		assert Graph(2, [DirectedEdge(0, 1)]) != Graph(2, [UndirectedEdge([0, 1])])

	def test_alphabets_matter(self):
		assert Graph(1) != Graph(1, alphabets=Alphabets(0, 1, 0))

	def test_other_types(self):
		assert Graph(1) != 1

	@given(graphs(), st.randoms(use_true_random=False))
	def test_any_edge_order(self, g, rnd):
		edges = list(g.edges)
		rnd.shuffle(edges)
		h = Graph(g.num_vertices, edges, g.vertex_labels, g.alphabets)
		assert g == h
		assert hash(g) == hash(h)
		assert len({g, h}) == 1


class TestMinimalType:
	def test_triangles(self):
		assert triangle().minimal_type() == GraphType.simple()
		assert triangle(True).minimal_type() == GraphType(directedness=D.DIRECTED)

	def test_mixed(self):
		g = Graph(2, [UndirectedEdge([0, 1]), DirectedEdge(0, 1)])
		assert g.minimal_type().directedness is D.MIXED
		# Different kinds on the same vertices are not parallel.
		assert not g.minimal_type().multi

	def test_multi_ignores_labels(self):
		g = Graph(2, [UndirectedEdge([0, 1], 0), UndirectedEdge([0, 1], 1)])
		assert g.minimal_type().multi

	def test_hyper_and_loops(self):
		t = Graph(3, [UndirectedEdge([0, 1, 2])]).minimal_type()
		assert t.hyper and not t.loops
		t = Graph(3, [UndirectedEdge(0)]).minimal_type()
		assert t.loops and not t.hyper
		t = Graph(3, [DirectedEdge([0, 1], [1, 2])]).minimal_type()
		assert t.loops and t.hyper

	def test_labelings(self):
		g = Graph(2, [DirectedEdge(0, 1, [0, 1])], vertex_labels=[0, 1])
		t = g.minimal_type()
		assert t.vertex_labeling is L.SINGLE
		assert t.directed_labeling is L.MULTI
		assert t.undirected_labeling is L.NONE

	@given(graphs())
	def test_graph_satisfies_its_minimal_type(self, g):
		t = g.minimal_type()
		g.validate(t)
		assert g.is_of_type(t)

	@given(graphs())
	def test_minimal_type_is_minimal(self, g):
		t = g.minimal_type()
		for field in ("hyper", "multi", "loops"):
			if getattr(t, field):
				lower = GraphType(**{**_asdict(t), field: False})
				assert not g.is_of_type(lower)


def _asdict(t):
	return {f: getattr(t, f) for f in t.__dataclass_fields__}


class TestValidate:
	@pytest.mark.parametrize(
		("graph", "t", "match"),
		[
			(Graph(2, [DirectedEdge(0, 1)]), GraphType(), "edge 0 is directed"),
			(
				Graph(2, [UndirectedEdge([0, 1])]),
				GraphType(directedness=D.DIRECTED),
				"edge 0 is undirected",
			),
			(Graph(3, [UndirectedEdge([0, 1, 2])]), GraphType(), "hyperedge"),
			(Graph(3, [UndirectedEdge(1)]), GraphType(), "loop"),
			(
				Graph(3, [UndirectedEdge([0, 1]), UndirectedEdge([1, 0])]),
				GraphType(),
				"edges 0 and 1 are parallel",
			),
			(Graph(2, vertex_labels=[0, 1]), GraphType(), "vertex 0 has 1 labels"),
			(
				Graph(2),
				GraphType(vertex_labeling=L.SINGLE),
				"vertex 0 has 0 labels",
			),
			(
				Graph(2, [DirectedEdge(0, 1, [0, 1])]),
				GraphType(directedness=D.DIRECTED, directed_labeling=L.SINGLE),
				"directed edge labeling is SINGLE",
			),
		],
	)
	def test_failures(self, graph, t, match):
		with pytest.raises(GraphTypeError, match=match):
			graph.validate(t)
		assert not graph.is_of_type(t)

	def test_edgeless_graph_fits_any_directedness(self):
		g = Graph(2)
		assert g.is_of_type(GraphType(directedness=D.DIRECTED))
		assert g.can_view_as(GraphType(directedness=D.DIRECTED))


class TestAsType:
	def test_unlabeled_to_labeled(self):
		g = triangle()
		h = g.as_type(GENERAL)
		assert h.is_of_type(GENERAL)
		assert all(s == {0} for s in h.vertex_labels)
		assert all(e.labels == {0} for e in h.edges)
		assert h.alphabets == Alphabets(1, 1, 0)
		assert h.minimal_type() == GraphType(
			vertex_labeling=L.SINGLE, undirected_labeling=L.SINGLE
		)

	def test_no_change_needed(self):
		g = Graph(2, [UndirectedEdge([0, 1], 0)], vertex_labels=[[0, 1], 1])
		assert g.as_type(GENERAL) is g

	def test_keeps_larger_alphabet(self):
		g = Graph(2, alphabets=Alphabets(5, 0, 0))
		h = g.as_type(GraphType(vertex_labeling=L.SINGLE))
		assert h.alphabets.vertex == 5

	def test_cannot_restrict(self):
		with pytest.raises(GraphTypeError):
			triangle(True).as_type(GraphType())

	@given(graphs())
	def test_general_view(self, g):
		h = g.as_type(GENERAL)
		assert h.is_of_type(GENERAL)
		assert h.num_vertices == g.num_vertices
		assert [e.endpoint_key() for e in h.edges] == [
			e.endpoint_key() for e in g.edges
		]


class TestBuilder:
	def test_example(self):
		b = GraphBuilder()
		a, c, d = (b.add_vertex(label) for label in (0, 1, 1))
		assert b.add_arc(a, c) == 0
		b.add_arc(c, d)
		b.add_arc(d, a)
		g = b.build()
		assert g.minimal_type() == GraphType(
			directedness=D.DIRECTED, vertex_labeling=L.SINGLE
		)
		assert b.num_vertices == 3 and b.num_edges == 3

	def test_add_vertices(self):
		b = GraphBuilder()
		assert b.add_vertices(3, labels=[1, 2]) == range(0, 3)
		assert b.add_vertices(2, labels=[1, 2]) == range(3, 5)
		assert b.build().vertex_labels == (frozenset({1, 2}),) * 5
		with pytest.raises(GraphError):
			b.add_vertices(-1)

	def test_unknown_vertex(self):
		b = GraphBuilder()
		b.add_vertex()
		with pytest.raises(GraphError, match="vertex 1"):
			b.add_edge([0, 1])
		with pytest.raises(GraphError):
			b.add_arc(0, 5)
		with pytest.raises(GraphError):
			b.set_vertex_labels(1, 0)

	def test_edits(self):
		b = GraphBuilder.from_graph(triangle())
		assert b.alphabets == Alphabets(0, 0, 0)
		b.alphabets = None
		b.set_edge_labels(0, 7)
		b.remove_edge(1)
		b.add_arc(0, 0, labels=3)
		b.set_edge_labels(2, 4)
		b.set_vertex_labels(2, [1])
		b.set_vertex_labels(0, 0)
		b.set_vertex_labels(1, 0)
		b.set_edge_labels(1, 0)
		g = b.build()
		assert g.edges == (
			UndirectedEdge([0, 1], 7),
			UndirectedEdge([2, 0], 0),
			DirectedEdge(0, 0, 4),
		)
		assert g.vertex_labels == ({0}, {0}, {1})
		with pytest.raises(GraphError):
			b.remove_edge(3)
		with pytest.raises(GraphError):
			b.set_edge_labels(-1, 0)

	def test_build_validates(self):
		b = GraphBuilder()
		with pytest.raises(GraphError):
			b.build()  # no vertices
		b.add_vertices(2)
		b.set_vertex_labels(0, 1)
		with pytest.raises(GraphError):
			b.build()  # half labeled

	def test_alphabets(self):
		b = GraphBuilder(Alphabets(4, 0, 0))
		b.add_vertex(0)
		assert b.build().alphabets == Alphabets(4, 0, 0)
		with pytest.raises(GraphError):
			b.alphabets = (1, 1, 1)

	def test_builds_are_independent(self):
		b = GraphBuilder()
		b.add_vertices(2)
		g = b.build()
		b.add_edge([0, 1])
		assert g.num_edges() == 0
		assert b.build().num_edges() == 1

	@given(graphs())
	def test_round_trip(self, g):
		assert GraphBuilder.from_graph(g).build() == g

	def test_long_edit_sequence(self):
		rnd = random.Random(0)
		b = GraphBuilder()
		b.add_vertices(50)
		for _ in range(2000):
			b.add_edge(rnd.sample(range(50), 2))
		for _ in range(500):
			b.remove_edge(rnd.randrange(b.num_edges))
		assert b.build().num_edges() == 1500

"""Tests for src/itgm/graphs/builder.py."""

import random

import pytest
from hypothesis import given

from itgm.errors import GraphError
from itgm.graphs.builder import GraphBuilder
from itgm.graphs.edges import DirectedEdge, UndirectedEdge
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets
from tests.strategies import graphs

D = Directedness
L = Labeling


def triangle():
	b = GraphBuilder()
	b.add_vertices(3)
	for u, v in [(0, 1), (1, 2), (2, 0)]:
		b.add_edge([u, v])
	return b.build()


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

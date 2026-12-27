"""Tests for src/itgm/graphs/edges.py."""

import pytest

from itgm.errors import GraphError
from itgm.graphs.edges import (
	BOTH,
	HEAD,
	MEMBER,
	TAIL,
	DirectedEdge,
	UndirectedEdge,
	edge_ends,
)
from itgm.graphs.labels import Part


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


def test_edge_ends():
	assert edge_ends(UndirectedEdge({2, 0})) == ((0, MEMBER), (2, MEMBER))
	assert edge_ends(DirectedEdge({3, 1}, {1, 0})) == ((0, HEAD), (1, BOTH), (3, TAIL))

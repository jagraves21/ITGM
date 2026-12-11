"""Tests for src/itgm/graphs/dataset.py."""

import pytest

from itgm.errors import GraphError, GraphTypeError
from itgm.graphs.dataset import Dataset
from itgm.graphs.graph import DirectedEdge, Graph, UndirectedEdge
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, LabelMap, LabelMaps

A = Alphabets(2, 1, 1)


def labeled(n, edges):
	return Graph(n, edges, vertex_labels=[i % 2 for i in range(n)], alphabets=A)


class TestDataset:
	def test_single(self):
		g = labeled(2, [UndirectedEdge([0, 1])])
		d = Dataset(g)
		assert d.is_single
		assert len(d) == 1 and d[0] is g and list(d) == [g]
		assert d.graphs == (g,)
		assert d.alphabets == A
		assert repr(d) == f"Dataset({g!r})"

	def test_many(self):
		gs = [labeled(2, []), labeled(3, [DirectedEdge(0, 2)])]
		d = Dataset(gs)
		assert not d.is_single
		assert len(d) == 2
		assert repr(d) == "Dataset(2 graphs)"

	def test_one_graph_in_a_list_is_not_single(self):
		g = labeled(1, [])
		assert not Dataset([g]).is_single
		assert Dataset([g]) != Dataset(g)

	def test_needs_a_graph(self):
		with pytest.raises(GraphError):
			Dataset([])
		with pytest.raises(GraphError):
			Dataset([Graph(1), "graph"])

	def test_alphabets_must_match(self):
		with pytest.raises(GraphError, match="graph 1 has alphabets"):
			Dataset([labeled(2, []), Graph(2, vertex_labels=[0, 1])])

	def test_label_maps(self):
		maps = LabelMaps(vertex=LabelMap(["C", "H", "O"]))
		d = Dataset(labeled(2, []), maps)
		assert d.label_maps is maps
		assert Dataset(labeled(2, [])).label_maps == LabelMaps()

	def test_label_map_too_short(self):
		with pytest.raises(GraphError, match="vertex label map has 1 names"):
			Dataset(labeled(2, []), LabelMaps(vertex=LabelMap(["C"])))
		with pytest.raises(GraphError):
			Dataset(labeled(2, []), {"vertex": LabelMap(["C", "H"])})

	def test_minimal_type(self):
		d = Dataset(
			[
				labeled(2, [UndirectedEdge([0, 1], 0)]),
				labeled(2, [DirectedEdge(0, 1, 0), DirectedEdge(0, 1, 0)]),
			]
		)
		assert d.minimal_type() == GraphType(
			directedness=Directedness.MIXED,
			multi=True,
			vertex_labeling=Labeling.SINGLE,
			undirected_labeling=Labeling.SINGLE,
			directed_labeling=Labeling.SINGLE,
		)

	def test_edgeless_graphs_do_not_force_undirected(self):
		d = Dataset([labeled(1, []), labeled(2, [DirectedEdge(0, 1)])])
		assert d.minimal_type().directedness is Directedness.DIRECTED
		assert Dataset(labeled(1, [])).minimal_type().directedness is (
			Directedness.UNDIRECTED
		)

	def test_validate(self):
		d = Dataset([labeled(2, []), labeled(2, [UndirectedEdge(0)])])
		d.validate(d.minimal_type())
		with pytest.raises(GraphTypeError, match="graph 1: edge 0 is a loop"):
			d.validate(GraphType(vertex_labeling=Labeling.SINGLE))

	def test_hashable(self):
		g = labeled(2, [])
		assert hash(Dataset(g)) == hash(Dataset(g))
		assert Dataset(g) != g

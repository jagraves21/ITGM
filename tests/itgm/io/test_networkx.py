"""Tests for src/itgm/io/networkx.py."""

import builtins

import pytest
from hypothesis import given

from itgm import (
	Dataset,
	DirectedEdge,
	Graph,
	GraphError,
	GraphTypeError,
	LabelMap,
	LabelMaps,
	UndirectedEdge,
)
from itgm.io import from_networkx, to_networkx
from tests.strategies import graphs

nx = pytest.importorskip("networkx")


def test_simple_undirected_graph_with_labels():
	G = nx.Graph()
	G.add_node("a", label="C")
	G.add_node("b", label="H")
	G.add_node("c", label="H")
	G.add_edge("a", "b", label="single")
	G.add_edge("a", "c", label="double")
	d = from_networkx(G)
	assert d.is_single
	g = d[0]
	assert g.vertex_labels == (frozenset({0}), frozenset({1}), frozenset({1}))
	assert g.edges == (UndirectedEdge({0, 1}, 0), UndirectedEdge({0, 2}, 1))
	assert d.label_maps == LabelMaps(
		vertex=LabelMap(["C", "H"]), undirected=LabelMap(["single", "double"])
	)


def test_unlabeled_digraph_with_loop():
	G = nx.DiGraph([(1, 2), (2, 2)])
	g = from_networkx(G)[0]
	assert g.edges == (DirectedEdge(0, 1), DirectedEdge(1, 1))
	assert g.minimal_type().loops
	assert from_networkx(G).label_maps == LabelMaps()


def test_multigraphs_keep_parallel_edges():
	G = nx.MultiGraph()
	G.add_edge(0, 1, label="x")
	G.add_edge(0, 1, label="y")
	g = from_networkx(G)[0]
	assert g.num_edges() == 2
	assert g.minimal_type().multi
	D = nx.MultiDiGraph([(0, 1), (0, 1), (1, 0)])
	assert from_networkx(D)[0].num_edges() == 3


def test_set_values_are_multi_labels_and_none_is_unlabeled():
	G = nx.Graph()
	G.add_node(0, label={"a", "b"})
	G.add_node(1, label=frozenset({"b"}))
	G.add_edge(0, 1, label=None)
	g = from_networkx(G)[0]
	assert [len(s) for s in g.vertex_labels] == [2, 1]
	assert g.edges[0].labels == frozenset()


def test_custom_attribute_names_and_non_string_names():
	G = nx.Graph()
	G.add_node("x", kind=7)
	G.add_edge("x", "x", w=(1, 2))
	d = from_networkx(G, vertex_label="kind", edge_label="w")
	assert d.label_maps.vertex == LabelMap([7])
	assert d.label_maps.undirected == LabelMap([(1, 2)])
	assert d[0].edges == (UndirectedEdge(0, 0),)


def test_several_graphs_share_labels():
	G1 = nx.Graph()
	G1.add_node(0, label="C")
	G2 = nx.Graph()
	G2.add_node(0, label="O")
	G2.add_node(1, label="C")
	G2.add_edge(0, 1)
	d = from_networkx([G1, G2])
	assert not d.is_single
	assert d.label_maps.vertex == LabelMap(["C", "O"])
	assert d[1].vertex_labels == (frozenset({1}), frozenset({0}))
	assert d[0].alphabets == d[1].alphabets


def test_from_networkx_errors():
	with pytest.raises(GraphError, match="at least one vertex"):
		from_networkx(nx.Graph())
	with pytest.raises(GraphError, match="item 1 is not a networkx graph"):
		from_networkx([nx.path_graph(2), "x"])
	G = nx.path_graph(2)
	G.nodes[0]["label"] = "a"
	with pytest.raises(GraphError, match="graph 0"):
		from_networkx([G])


def test_to_networkx_classes():
	assert type(to_networkx(Graph(2, [UndirectedEdge({0, 1})]))) is nx.Graph
	assert type(to_networkx(Graph(2, [DirectedEdge(0, 1)]))) is nx.DiGraph
	multi = Graph(2, [UndirectedEdge({0, 1}), UndirectedEdge({0, 1})])
	assert type(to_networkx(multi)) is nx.MultiGraph
	multi_d = Graph(2, [DirectedEdge(0, 1), DirectedEdge(0, 1)])
	assert type(to_networkx(multi_d)) is nx.MultiDiGraph
	assert type(to_networkx(Graph(3))) is nx.Graph


def test_to_networkx_labels_and_maps():
	g = Graph(2, [DirectedEdge(0, 1, {0, 1})], [{0}, {1}])
	maps = LabelMaps(vertex=LabelMap(["C", "H"]), directed=LabelMap(["p", "q"]))
	G = to_networkx(Dataset(g, maps))
	assert G.nodes[0] == {"label": "C"}
	assert G.edges[0, 1] == {"label": frozenset({"p", "q"})}
	G = to_networkx(g, vertex_label="v", edge_label="e")
	assert G.nodes[1] == {"v": 1}
	assert G.edges[0, 1] == {"e": frozenset({0, 1})}
	G = to_networkx(Dataset(g, maps), label_maps=LabelMaps())
	assert G.nodes[0] == {"label": 0}


def test_to_networkx_dataset_gives_list():
	g = Graph(1)
	out = to_networkx(Dataset([g, g]))
	assert isinstance(out, list) and len(out) == 2


def test_to_networkx_errors():
	with pytest.raises(GraphTypeError, match="mixed"):
		to_networkx(Graph(2, [UndirectedEdge({0, 1}), DirectedEdge(0, 1)]))
	with pytest.raises(GraphTypeError, match="hyperedges"):
		to_networkx(Graph(3, [UndirectedEdge({0, 1, 2})]))
	with pytest.raises(GraphTypeError, match="hyperedges"):
		to_networkx(Graph(3, [DirectedEdge({0, 1}, 2)]))
	with pytest.raises(GraphError):
		to_networkx("x")


def _contents(G):
	"""Nodes and edges of a networkx graph, with data, in a comparable form."""
	nodes = sorted(G.nodes(data=True), key=repr)
	ends = (
		(lambda a, b: (a, b))
		if G.is_directed()
		else (lambda a, b: tuple(sorted((a, b))))
	)
	edges = sorted(((*ends(a, b), d) for a, b, d in G.edges(data=True)), key=repr)
	return nodes, edges


@given(graphs())
def test_round_trip(g):
	t = g.minimal_type()
	if t.hyper or t.directedness.value == "mixed":
		with pytest.raises(GraphTypeError):
			to_networkx(g)
		return
	G = to_networkx(g)
	back = from_networkx(G)
	# Labels are renumbered by first appearance; their names are g's integers.
	assert back[0].minimal_type() == t
	assert _contents(to_networkx(back)) == _contents(G)


def test_round_trip_is_exact_when_labels_appear_in_order():
	g = Graph(
		3,
		[UndirectedEdge({0, 1}, 0), UndirectedEdge({1, 2}, 1), UndirectedEdge(2, 0)],
		[{0}, {1}, {0}],
	)
	back = from_networkx(to_networkx(g))
	assert back[0] == g


def test_missing_networkx_message(monkeypatch):
	real_import = builtins.__import__

	def fake_import(name, *args, **kwargs):
		if name == "networkx":
			raise ImportError("no networkx")
		return real_import(name, *args, **kwargs)

	monkeypatch.setattr(builtins, "__import__", fake_import)
	with pytest.raises(ImportError, match=r"pip install itgm\[networkx\]"):
		to_networkx(Graph(1))

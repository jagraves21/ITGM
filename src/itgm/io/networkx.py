"""Conversion to and from `networkx <https://networkx.org>`_ graphs.

networkx is optional (``pip install itgm[networkx]``); it is imported only when
these functions are called.

* Nodes become vertices ``0 .. n-1`` in ``G.nodes`` order.
* A node or edge attribute (``"label"`` by default) gives the label name. A
  ``set`` or ``frozenset`` value gives several labels; ``None`` or a missing
  attribute gives none. Names are numbered in order of first appearance.
* ``Graph`` and ``MultiGraph`` edges become undirected edges, ``DiGraph`` and
  ``MultiDiGraph`` edges become directed edges; ``(v, v)`` is a loop.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from typing import Any

from itgm.errors import GraphError, GraphTypeError
from itgm.graphs import (
	Dataset,
	DirectedEdge,
	Directedness,
	Graph,
	Labeling,
	LabelMap,
	LabelMaps,
	Part,
	UndirectedEdge,
)
from itgm.io._text import Assembler


def _networkx():
	try:
		import networkx
	except ImportError:
		raise ImportError(
			"this function needs networkx; install it with: pip install itgm[networkx]"
		) from None
	return networkx


def _is_nx_graph(x: object) -> bool:
	return hasattr(x, "is_directed") and hasattr(x, "is_multigraph")


def _label_set(value: Any, asm: Assembler, part: Part) -> frozenset[int]:
	if value is None:
		return frozenset()
	if isinstance(value, (set, frozenset)):
		return frozenset(asm.label(part, name) for name in value)
	return frozenset({asm.label(part, value)})


def from_networkx(
	graphs: Any, vertex_label: str = "label", edge_label: str = "label"
) -> Dataset:
	"""Convert a networkx graph, or an iterable of them, to a :class:`Dataset`.

	One graph gives a single-graph dataset; an iterable gives a collection
	whose graphs share label numbering and alphabets. Label names keep their
	Python values.
	"""
	single = _is_nx_graph(graphs)
	items: Iterable[Any] = [graphs] if single else graphs
	asm = Assembler()
	for i, G in enumerate(items):
		if not _is_nx_graph(G):
			raise GraphError(f"item {i} is not a networkx graph: {G!r}")
		index = {node: v for v, node in enumerate(G.nodes)}
		vlabels = [
			_label_set(data.get(vertex_label), asm, Part.VERTEX)
			for _, data in G.nodes(data=True)
		]
		directed = G.is_directed()
		part = Part.DIRECTED if directed else Part.UNDIRECTED
		edges = []
		for a, b, data in G.edges(data=True):
			labels = _label_set(data.get(edge_label), asm, part)
			if directed:
				edges.append(DirectedEdge(index[a], index[b], labels))
			else:
				edges.append(UndirectedEdge({index[a], index[b]}, labels))
		asm.add(len(index), vlabels, edges, "the graph" if single else f"graph {i}")
	return asm.build(single, error=GraphError)


def _converter(labeling: Labeling, labels: LabelMap | None):
	def name(label: int) -> Hashable:
		return label if labels is None else labels.name(label)

	def convert(s: frozenset[int]) -> Any:
		if labeling is Labeling.MULTI:
			return frozenset(name(x) for x in s)
		return name(next(iter(s)))

	return convert


def _to_nx(g: Graph, maps: LabelMaps, vertex_label: str, edge_label: str):
	nx = _networkx()
	t = g.minimal_type()
	if t.directedness is Directedness.MIXED:
		raise GraphTypeError("networkx has no mixed graphs; this graph is mixed")
	if t.hyper:
		raise GraphTypeError("networkx has no hyperedges; this graph has one")
	directed = t.directedness is Directedness.DIRECTED
	if directed:
		G = nx.MultiDiGraph() if t.multi else nx.DiGraph()
	else:
		G = nx.MultiGraph() if t.multi else nx.Graph()
	vname = _converter(t.vertex_labeling, maps.vertex)
	for v, s in enumerate(g.vertex_labels):
		G.add_node(v, **({vertex_label: vname(s)} if s else {}))
	part = Part.DIRECTED if directed else Part.UNDIRECTED
	ename = _converter(t.labeling(part), maps.get(part))
	for e in g.edges:
		if isinstance(e, UndirectedEdge):
			a, b = (*e.vertices, *e.vertices)[:2]
		else:
			(a,), (b,) = e.tail, e.head
		G.add_edge(a, b, **({edge_label: ename(e.labels)} if e.labels else {}))
	return G


def to_networkx(
	data: Graph | Dataset,
	label_maps: LabelMaps | None = None,
	vertex_label: str = "label",
	edge_label: str = "label",
) -> Any:
	"""Convert a graph or dataset to networkx.

	A :class:`Graph` or single-graph :class:`Dataset` gives one networkx graph;
	a collection gives a list. The class is ``Graph``, ``DiGraph``,
	``MultiGraph`` or ``MultiDiGraph``, from the graph's minimal type. Labels
	are stored under ``vertex_label`` and ``edge_label``: one name for a
	single-labeled part, a ``frozenset`` for a multi-labeled one. Names come from
	``label_maps`` (by default the dataset's); without a map, the integer is
	used. Raises :class:`~itgm.errors.GraphTypeError` for mixed graphs and
	hyperedges.
	"""
	if isinstance(data, Graph):
		maps = label_maps or LabelMaps()
		return _to_nx(data, maps, vertex_label, edge_label)
	if not isinstance(data, Dataset):
		raise GraphError(f"expected a Graph or a Dataset, got {data!r}")
	maps = label_maps if label_maps is not None else data.label_maps
	out = [_to_nx(g, maps, vertex_label, edge_label) for g in data]
	return out[0] if data.is_single else out

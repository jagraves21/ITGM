"""The JSON forms of graphs, types and settings in the shared test vectors."""

from __future__ import annotations

from itgm import Dataset, Graph, GraphType, Part, UndirectedEdge
from itgm.codes import CodeConfig

DIGITS = 9


def real(x: float) -> float:
	return round(x, DIGITS)


def type_json(t: GraphType) -> dict:
	return {
		"directedness": t.directedness.name,
		"hyper": t.hyper,
		"multi": t.multi,
		"loops": t.loops,
		"vertex_labeling": t.vertex_labeling.name,
		"undirected_labeling": t.undirected_labeling.name,
		"directed_labeling": t.directed_labeling.name,
	}


def graph_json(g: Graph) -> dict:
	edges = []
	for e in g.edges:
		if isinstance(e, UndirectedEdge):
			edges.append({"vertices": sorted(e.vertices), "labels": sorted(e.labels)})
		else:
			edges.append(
				{
					"tail": sorted(e.tail),
					"head": sorted(e.head),
					"labels": sorted(e.labels),
				}
			)
	a = g.alphabets
	return {
		"num_vertices": g.num_vertices,
		"vertex_labels": [sorted(s) for s in g.vertex_labels],
		"edges": edges,
		"alphabets": [a.vertex, a.undirected, a.directed],
	}


def dataset_json(d: Dataset) -> dict:
	maps = {}
	for part in Part:
		m = d.label_maps.get(part)
		maps[part.value] = None if m is None else [str(n) for n in m]
	return {
		"single": d.is_single,
		"graphs": [graph_json(g) for g in d],
		"label_maps": maps,
	}


def config_name(c: CodeConfig) -> str:
	return f"{c.integer_code.name} {c.count_code.name} {c.canonical_form}"

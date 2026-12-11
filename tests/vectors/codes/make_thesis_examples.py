"""Regenerate thesis_examples.json from the Python implementation.

Run from the repository root: ``python -m tests.vectors.codes.make_thesis_examples``.
Only regenerate after a deliberate change to the codes; the Python tests check
the thesis's own matrices and ranks independently of this file.
"""

import json
from pathlib import Path

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.codes import COUNT_CODES, INTEGER_CODES, CodeConfig, GraphCode
from itgm.codes.canonical import CANONICAL_FORMS
from tests.itgm.codes import thesis


def graph_json(g: Graph) -> dict:
	edges = []
	for e in g.edges:
		if isinstance(e, UndirectedEdge):
			edges.append({"vertices": sorted(e.vertices), "labels": sorted(e.labels)})
		else:
			assert isinstance(e, DirectedEdge)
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


def main() -> None:
	examples = []
	for name, make in thesis.EXAMPLES.items():
		g = make()
		t = g.minimal_type()
		codewords = {}
		for ic in INTEGER_CODES:
			for cc in COUNT_CODES:
				for form in CANONICAL_FORMS:
					code = GraphCode(t, g.alphabets, CodeConfig(cc, form, ic))
					codewords[f"{ic.name} {cc.name} {form}"] = {
						"bits": str(code.encode(g)),
						"length": code.length(g),
						"theoretical": round(code.length(g, theoretical=True), 9),
					}
		examples.append(
			{
				"name": name,
				"graph": graph_json(g),
				"type": {
					"directedness": t.directedness.name,
					"hyper": t.hyper,
					"multi": t.multi,
					"loops": t.loops,
					"vertex_labeling": t.vertex_labeling.name,
					"undirected_labeling": t.undirected_labeling.name,
					"directed_labeling": t.directed_labeling.name,
				},
				"codewords": codewords,
			}
		)
	data = {
		"description": (
			"Chapter 6 worked examples of the thesis (vertices a, b, c, ... are "
			"0, 1, 2, ...) and their codewords under each integer code, count code and "
			"canonical form."
		),
		"examples": examples,
	}
	out = Path(__file__).with_name("thesis_examples.json")
	out.write_text(json.dumps(data, indent="\t") + "\n")


if __name__ == "__main__":
	main()

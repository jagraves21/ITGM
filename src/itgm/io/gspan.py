"""The gSpan / FSG transaction format.

::

	t # 0
	v 0 6
	v 1 8
	e 0 1 2
	t # 1
	...

* ``t # <id>`` starts a graph; a final ``t # -1`` is allowed and ignored.
* ``v <id> <label>`` adds a vertex; ids start at 0 in each graph and go up by 1.
* ``e <a> <b> <label>`` adds an undirected edge.

This is the input format of gSpan, Gaston and similar frequent subgraph miners.
"""

from __future__ import annotations

from itgm.errors import GraphError, GraphTypeError
from itgm.graphs import Dataset, Directedness, Graph, Labeling, Part, UndirectedEdge
from itgm.io._text import (
	Assembler,
	Dest,
	Location,
	Source,
	as_dataset,
	label_text,
	open_dest,
	open_source,
	parse_int,
)


def read_gspan(source: Source) -> Dataset:
	"""Read a gSpan transaction file as a collection :class:`Dataset`.

	Label names are strings, numbered in order of first appearance.
	"""
	asm = Assembler()
	with open_source(source) as (f, name):
		loc = Location(name)
		current: tuple[list, list, int] | None = None
		done = False

		def finish() -> None:
			if current is not None:
				vlabels, edges, line = current
				if not vlabels:
					raise loc.error("the graph has no vertices", line)
				where = f"{name}, graph starting on line {line}"
				asm.add(len(vlabels), vlabels, edges, where)

		for number, raw in enumerate(f, 1):
			loc.line = number
			tokens = raw.split()
			if not tokens:
				continue
			if done:
				raise loc.error("text after the final 't # -1'")
			key = tokens[0]
			if key == "t":
				if len(tokens) != 3 or tokens[1] != "#":
					raise loc.error("expected 't # <id>'")
				finish()
				if tokens[2] == "-1":
					current, done = None, True
				else:
					current = ([], [], number)
				continue
			if current is None:
				raise loc.error(f"{key!r} line before the first 't # <id>' line")
			vlabels, edges, _ = current
			if key == "v":
				if len(tokens) != 3:
					raise loc.error("expected 'v <id> <label>'")
				v = parse_int(tokens[1], loc, "the vertex id")
				if v != len(vlabels):
					raise loc.error(f"expected vertex id {len(vlabels)}, got {v}")
				vlabels.append(frozenset({asm.label(Part.VERTEX, tokens[2])}))
			elif key == "e":
				if len(tokens) != 4:
					raise loc.error("expected 'e <id> <id> <label>'")
				a, b = (parse_int(t, loc, "a vertex id") for t in tokens[1:3])
				for v in (a, b):
					if v >= len(vlabels):
						raise loc.error(f"vertex {v} has not been defined")
				label = asm.label(Part.UNDIRECTED, tokens[3])
				edges.append(UndirectedEdge({a, b}, label))
			else:
				raise loc.error(f"unknown line type {key!r}")
		finish()
	return asm.build(single=False)


def format_gspan(data: Graph | Dataset, unlabeled: str = "0") -> str:
	"""Return the gSpan text of a graph or dataset; see :func:`write_gspan`."""
	data = as_dataset(data)
	vmap, umap = data.label_maps.vertex, data.label_maps.undirected
	lines = []
	for i, g in enumerate(data):
		t = g.minimal_type()
		if t.directedness is not Directedness.UNDIRECTED:
			raise GraphTypeError(f"graph {i}: gSpan graphs are undirected")
		if t.hyper:
			raise GraphTypeError(f"graph {i}: gSpan has no hyperedges")
		if Labeling.MULTI in (t.vertex_labeling, t.undirected_labeling):
			raise GraphTypeError(f"graph {i}: gSpan has one label per element")
		lines.append(f"t # {i}")
		for v, s in enumerate(g.vertex_labels):
			label = label_text(next(iter(s)), vmap) if s else unlabeled
			lines.append(f"v {v} {label}")
		for e in g.edges:
			a, b = min(e.vertices), max(e.vertices)
			label = label_text(next(iter(e.labels)), umap) if e.labels else unlabeled
			lines.append(f"e {a} {b} {label}")
	return "\n".join(lines) + "\n"


def write_gspan(data: Graph | Dataset, dest: Dest, unlabeled: str = "0") -> None:
	"""Write a graph or dataset as a gSpan transaction file.

	Graphs must be undirected, without hyperedges, and at most single-labeled.
	Label names come from the dataset's label maps, or are the integers when
	there is none; elements of an unlabeled part get the label ``unlabeled``.
	"""
	if not isinstance(unlabeled, str) or not unlabeled or " " in unlabeled:
		raise GraphError("unlabeled must be a non-empty string without spaces")
	text = format_gspan(data, unlabeled)
	with open_dest(dest) as f:
		f.write(text)

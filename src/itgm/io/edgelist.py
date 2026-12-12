"""Plain edge lists, such as SNAP and KONECT files.

Each line is ``<a> <b>`` or ``<a> <b> <label>``, separated by whitespace or
commas. Lines starting with ``#`` or ``%`` are comments. Vertex ids may be any
tokens; they become vertices ``0 .. n-1`` in order of first appearance, so
vertices without edges are not represented.
"""

from __future__ import annotations

from itgm.errors import GraphError, GraphTypeError
from itgm.graphs import (
	Dataset,
	DirectedEdge,
	Directedness,
	Graph,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.io._text import (
	Assembler,
	Dest,
	Location,
	Names,
	Source,
	as_dataset,
	label_text,
	open_dest,
	open_source,
)


def read_edgelist(source: Source, directed: bool = False) -> Dataset:
	"""Read an edge list as a single-graph :class:`Dataset`.

	A third column, when present, is the edge label (as a string name).
	"""
	asm = Assembler()
	part = Part.DIRECTED if directed else Part.UNDIRECTED
	vertices = Names()
	edges = []
	with open_source(source) as (f, name):
		loc = Location(name)
		for number, raw in enumerate(f, 1):
			loc.line = number
			line = raw.strip()
			if not line or line[0] in "#%":
				continue
			tokens = line.replace(",", " ").split()
			if len(tokens) not in (2, 3):
				raise loc.error("expected '<a> <b>' or '<a> <b> <label>'")
			a, b = vertices(tokens[0]), vertices(tokens[1])
			labels = {asm.label(part, tokens[2])} if len(tokens) == 3 else ()
			if directed:
				edges.append(DirectedEdge(a, b, labels))
			else:
				edges.append(UndirectedEdge({a, b}, labels))
		if not edges:
			raise loc.error("the file has no edges", 0)
		asm.add(len(vertices), [frozenset()] * len(vertices), edges, name)
		return asm.build(single=True)


def format_edgelist(data: Graph | Dataset) -> str:
	"""Return the edge-list text of one graph; see :func:`write_edgelist`."""
	data = as_dataset(data)
	if len(data) != 1:
		raise GraphError(f"an edge list holds one graph, got {len(data)}")
	g = data[0]
	t = g.minimal_type()
	if t.directedness is Directedness.MIXED:
		raise GraphTypeError("an edge list cannot mix directed and undirected edges")
	if t.hyper:
		raise GraphTypeError("an edge list has no hyperedges")
	if t.vertex_labeling is not Labeling.NONE:
		raise GraphTypeError("an edge list has no vertex labels")
	part = Part.DIRECTED if t.directedness is Directedness.DIRECTED else Part.UNDIRECTED
	if t.labeling(part) is Labeling.MULTI:
		raise GraphTypeError("an edge list has at most one label per edge")
	labels = data.label_maps.get(part)
	lines = []
	for e in g.edges:
		if isinstance(e, UndirectedEdge):
			a, b = min(e.vertices), max(e.vertices)
		else:
			(a,), (b,) = e.tail, e.head
		line = f"{a} {b}"
		if e.labels:
			line += " " + label_text(next(iter(e.labels)), labels)
		lines.append(line)
	return "\n".join(lines) + "\n" if lines else ""


def write_edgelist(data: Graph | Dataset, dest: Dest) -> None:
	"""Write one graph as an edge list, with vertex ids ``0 .. n-1``.

	The graph must be undirected or directed (not mixed), without hyperedges or
	vertex labels, and at most single-labeled. Vertices without edges are lost.
	"""
	text = format_edgelist(data)
	with open_dest(dest) as f:
		f.write(text)

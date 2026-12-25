"""The native graph file format (``.itgm``).

A line-based text format that stores integer labels only::

	itgm graph 1
	alphabets 2 2 1
	graph 4
	v 0 0
	v 1 1
	v 2 1
	v 3 0 1
	u 0 1 : 0
	d 0 1 -> 2 3 : 0

* The header is ``itgm graph 1`` (one graph) or ``itgm dataset 1`` (a collection).
* ``alphabets <v> <u> <d>`` is optional and comes before the first graph; when
  absent, each size is the largest label of that part in the file plus one.
* ``graph <n>`` starts a graph with vertices ``0 .. n-1``.
* ``v <i> <labels...>`` gives the labels of vertex ``i``. Vertex lines are left
  out when vertices are unlabeled; otherwise every vertex has one, in order.
* ``u <vertices...> [: <labels...>]`` is an undirected (hyper)edge.
* ``d <tail...> -> <head...> [: <labels...>]`` is a directed (hyper)edge.
* ``#`` starts a comment; blank lines are ignored. Edges keep their order.

Label names live in a separate ``.labels`` file (:mod:`itgm.io.label_maps`).
"""

from __future__ import annotations

from itgm.errors import GraphError
from itgm.graphs import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Edge,
	Graph,
	LabelMaps,
	Part,
	UndirectedEdge,
)
from itgm.io._text import (
	Dest,
	Location,
	Source,
	as_dataset,
	open_dest,
	open_source,
	parse_int,
)
from itgm.io.label_maps import read_label_maps, write_label_maps

_KINDS = ("graph", "dataset")


class _Block:
	"""One ``graph`` block as read, before its alphabets are known."""

	def __init__(self, n: int, line: int) -> None:
		self.n = n
		self.line = line
		self.vertex_labels: list[frozenset[int]] = []
		self.edges: list[Edge] = []


def _ints(tokens: list[str], loc: Location, what: str) -> list[int]:
	return [parse_int(t, loc, what) for t in tokens]


def _split_labels(tokens: list[str], loc: Location) -> tuple[list[str], list[int]]:
	if ":" not in tokens:
		return tokens, []
	i = tokens.index(":")
	labels = tokens[i + 1 :]
	if ":" in labels:
		raise loc.error("more than one ':' on a line")
	if not labels:
		raise loc.error("':' must be followed by at least one label")
	return tokens[:i], _ints(labels, loc, "a label")


def _vertices(tokens: list[str], block: _Block, loc: Location, what: str) -> list[int]:
	if not tokens:
		raise loc.error(f"the edge {what} is empty")
	vs = _ints(tokens, loc, "a vertex")
	bad = [v for v in vs if v >= block.n]
	if bad:
		raise loc.error(f"vertex {bad[0]} does not exist; the graph has {block.n}")
	return vs


def _parse(f, loc: Location) -> tuple[str, Alphabets | None, list[_Block]]:
	kind = None
	alphabets = None
	blocks: list[_Block] = []
	for number, raw in enumerate(f, 1):
		loc.line = number
		text = raw.split("#", 1)[0]
		tokens = text.replace("->", " -> ").replace(":", " : ").split()
		if not tokens:
			continue
		key, args = tokens[0], tokens[1:]
		if kind is None:
			if key != "itgm" or len(args) != 2 or args[0] not in _KINDS:
				raise loc.error(
					"expected the header 'itgm graph 1' or 'itgm dataset 1', "
					f"got {text.strip()!r}"
				)
			if args[1] != "1":
				raise loc.error(f"unsupported format version {args[1]!r}")
			kind = args[0]
		elif key == "alphabets":
			if blocks or alphabets is not None:
				raise loc.error("'alphabets' must come once, before the first graph")
			if len(args) != 3:
				raise loc.error(
					"'alphabets' takes three sizes: vertex undirected directed"
				)
			alphabets = Alphabets(*_ints(args, loc, "an alphabet size"))
		elif key == "graph":
			if len(args) != 1:
				raise loc.error("'graph' takes one number: the number of vertices")
			n = parse_int(args[0], loc, "the number of vertices")
			if n < 1:
				raise loc.error("a graph needs at least one vertex")
			if kind == "graph" and blocks:
				raise loc.error("a 'graph' file holds one graph; use 'itgm dataset 1'")
			blocks.append(_Block(n, number))
		elif not blocks:
			raise loc.error(f"{key!r} line before the first 'graph' line")
		elif key == "v":
			block = blocks[-1]
			if not args:
				raise loc.error("'v' needs a vertex number")
			v = parse_int(args[0], loc, "the vertex")
			expected = len(block.vertex_labels)
			if v != expected:
				raise loc.error(f"expected vertex {expected}, got {v}")
			if v >= block.n:
				raise loc.error(f"vertex {v} does not exist; the graph has {block.n}")
			block.vertex_labels.append(frozenset(_ints(args[1:], loc, "a label")))
		elif key == "u":
			block = blocks[-1]
			vs, labels = _split_labels(args, loc)
			if "->" in vs:
				raise loc.error("'->' in an undirected edge; use 'd' for directed")
			vs = _vertices(vs, block, loc, "vertex set")
			block.edges.append(UndirectedEdge(vs, labels))
		elif key == "d":
			block = blocks[-1]
			vs, labels = _split_labels(args, loc)
			if vs.count("->") != 1:
				raise loc.error("a directed edge needs exactly one '->'")
			i = vs.index("->")
			tail = _vertices(vs[:i], block, loc, "tail")
			head = _vertices(vs[i + 1 :], block, loc, "head")
			block.edges.append(DirectedEdge(tail, head, labels))
		else:
			raise loc.error(f"unknown line type {key!r}")
	if kind is None:
		raise loc.error("the file is empty; expected the header 'itgm graph 1'", 0)
	if not blocks:
		raise loc.error("the file has no 'graph' line", 0)
	return kind, alphabets, blocks


def _build(blocks: list[_Block], alphabets: Alphabets | None, loc: Location):
	for b in blocks:
		if b.vertex_labels and len(b.vertex_labels) != b.n:
			raise loc.error(
				f"the graph has {b.n} vertices but only {len(b.vertex_labels)} "
				"'v' lines; give every vertex a line or none",
				b.line,
			)
	if alphabets is None:
		sizes = {p: 0 for p in Part}
		for b in blocks:
			for s in b.vertex_labels:
				sizes[Part.VERTEX] = max(sizes[Part.VERTEX], max(s, default=-1) + 1)
			for e in b.edges:
				sizes[e.part] = max(sizes[e.part], max(e.labels, default=-1) + 1)
		alphabets = Alphabets(*(sizes[p] for p in Part))
	graphs = []
	for b in blocks:
		try:
			graphs.append(Graph(b.n, b.edges, b.vertex_labels or None, alphabets))
		except GraphError as exc:
			raise loc.error(f"graph starting here: {exc}", b.line) from None
	return graphs


def read_dataset(source: Source, labels: Source | None = None) -> Dataset:
	"""Read a :class:`Dataset` from a ``.itgm`` file.

	``labels``, when given, is a ``.labels`` file with the label maps.
	"""
	with open_source(source) as (f, name):
		loc = Location(name)
		kind, alphabets, blocks = _parse(f, loc)
		graphs = _build(blocks, alphabets, loc)
	maps = read_label_maps(labels) if labels is not None else LabelMaps()
	return Dataset(graphs[0] if kind == "graph" else graphs, maps)


def read_graph(source: Source) -> Graph:
	"""Read the one graph in a ``.itgm`` file (either header is accepted)."""
	data = read_dataset(source)
	if len(data) != 1:
		raise GraphError(f"expected one graph, but the file has {len(data)}")
	return data[0]


def _labels(labels: frozenset[int]) -> str:
	return " ".join(map(str, sorted(labels)))


def _edge_line(e: Edge) -> str:
	if isinstance(e, UndirectedEdge):
		line = "u " + _labels(e.vertices)
	else:
		line = f"d {_labels(e.tail)} -> {_labels(e.head)}"
	return f"{line} : {_labels(e.labels)}" if e.labels else line


def graph_lines(g: Graph) -> list[str]:
	"""The lines of one graph, from its ``graph`` line on."""
	lines = [f"graph {g.num_vertices}"]
	if any(g.vertex_labels):
		lines.extend(
			f"v {v} {_labels(s)}".rstrip() for v, s in enumerate(g.vertex_labels)
		)
	lines.extend(_edge_line(e) for e in g.edges)
	return lines


def format_dataset(data: Graph | Dataset) -> str:
	"""Return the ``.itgm`` text of a graph or dataset."""
	data = as_dataset(data)
	a = data.alphabets
	kind = "graph" if data.is_single else "dataset"
	lines = [f"itgm {kind} 1", f"alphabets {a.vertex} {a.undirected} {a.directed}"]
	for g in data:
		lines += graph_lines(g)
	return "\n".join(lines) + "\n"


def write_dataset(
	data: Graph | Dataset, dest: Dest, labels: Dest | None = None
) -> None:
	"""Write a graph or dataset to a ``.itgm`` file.

	``labels``, when given, receives the dataset's label maps as a ``.labels``
	file. Alphabets are always written, so reading the file back gives an equal
	dataset.
	"""
	data = as_dataset(data)
	text = format_dataset(data)
	if labels is not None:
		write_label_maps(data.label_maps, labels)
	with open_dest(dest) as f:
		f.write(text)


def write_graph(g: Graph, dest: Dest) -> None:
	"""Write one graph to a ``.itgm`` file."""
	if not isinstance(g, Graph):
		raise GraphError(f"expected a Graph, got {g!r}")
	write_dataset(g, dest)

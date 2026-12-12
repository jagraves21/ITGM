"""The SUBDUE graph format (``.g``).

::

	% comment
	XP
	v 1 C
	v 2 H
	u 1 2 bond
	d 2 1 "points to"

* ``v <id> <label>`` adds a vertex; ids start at 1 in each graph and go up by 1.
* ``u <a> <b> <label>`` is an undirected edge, ``d <a> <b> <label>`` a directed
  edge, and ``e <a> <b> <label>`` is directed (as in SUBDUE) unless
  ``e_directed=False``. ``a == b`` is a loop.
* ``XP`` starts a positive example and ``XN`` a negative one. A file with no
  ``XP`` or ``XN`` holds one graph.
* Labels are single tokens or quoted strings; ``%`` starts a comment.
"""

from __future__ import annotations

import shlex

from itgm.errors import GraphError, GraphTypeError
from itgm.graphs import Dataset, DirectedEdge, Graph, Labeling, Part, UndirectedEdge
from itgm.io._text import (
	Assembler,
	Dest,
	Location,
	Source,
	as_dataset,
	open_dest,
	open_source,
	parse_int,
)


def _tokens(line: str, loc: Location) -> list[str]:
	lex = shlex.shlex(line, posix=True)
	lex.commenters = "%"
	lex.whitespace_split = True
	try:
		return list(lex)
	except ValueError as exc:
		raise loc.error(str(exc)) from None


class _Example:
	def __init__(self, where: str) -> None:
		self.where = where
		self.vertex_labels: list[frozenset[int]] = []
		self.edges: list = []


def read_subdue(
	source: Source, e_directed: bool = True, negative: bool = False
) -> Dataset:
	"""Read a SUBDUE ``.g`` file.

	Returns the positive examples, or the negative ones if ``negative`` is true.
	A file without ``XP`` or ``XN`` lines gives a single-graph dataset. Label
	names are strings, numbered in order of first appearance.
	"""
	asm = Assembler()
	examples: list[tuple[bool, _Example]] = []
	markers = False
	with open_source(source) as (f, name):
		loc = Location(name)
		current: _Example | None = None
		for number, raw in enumerate(f, 1):
			loc.line = number
			tokens = _tokens(raw, loc)
			if not tokens:
				continue
			key = tokens[0]
			if key in ("XP", "XN"):
				if len(tokens) != 1:
					raise loc.error(f"{key!r} takes no arguments")
				markers = True
				current = _Example(f"{name}, example starting on line {number}")
				examples.append((key == "XN", current))
				continue
			if current is None:
				current = _Example(name)
				examples.append((False, current))
			if key == "v":
				if len(tokens) != 3:
					raise loc.error("expected 'v <id> <label>'")
				v = parse_int(tokens[1], loc, "the vertex id")
				expected = len(current.vertex_labels) + 1
				if v != expected:
					raise loc.error(f"expected vertex id {expected}, got {v}")
				label = asm.label(Part.VERTEX, tokens[2])
				current.vertex_labels.append(frozenset({label}))
			elif key in ("e", "u", "d"):
				if len(tokens) != 4:
					raise loc.error(f"expected '{key} <id> <id> <label>'")
				n = len(current.vertex_labels)
				a, b = (parse_int(t, loc, "a vertex id") for t in tokens[1:3])
				for v in (a, b):
					if not 1 <= v <= n:
						raise loc.error(f"vertex {v} has not been defined")
				directed = key == "d" or (key == "e" and e_directed)
				part = Part.DIRECTED if directed else Part.UNDIRECTED
				label = asm.label(part, tokens[3])
				if directed:
					current.edges.append(DirectedEdge(a - 1, b - 1, label))
				else:
					current.edges.append(UndirectedEdge({a - 1, b - 1}, label))
			else:
				raise loc.error(f"unknown line type {key!r}")
		if not examples:
			raise loc.error("the file has no graphs", 0)
		for is_negative, ex in examples:
			if is_negative != negative:
				continue
			if not ex.vertex_labels:
				raise loc.error(f"{ex.where}: the graph has no vertices", 0)
			asm.add(len(ex.vertex_labels), ex.vertex_labels, ex.edges, ex.where)
		kind = "negative" if negative else "positive"
		if not len(asm):
			raise loc.error(f"the file has no {kind} examples", 0)
	return asm.build(single=not markers)


def _quote(text: str) -> str:
	if text and not any(c.isspace() or c in "\"'%\\" for c in text):
		return text
	return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _check(g: Graph, i: int) -> None:
	t = g.minimal_type()
	if t.hyper:
		raise GraphTypeError(f"graph {i}: SUBDUE has no hyperedges")
	for part in Part:
		if t.labeling(part) is Labeling.MULTI:
			raise GraphTypeError(
				f"graph {i}: SUBDUE has one label per element, but {part.value} "
				"labels are multi"
			)


def format_subdue(data: Graph | Dataset, unlabeled: str = "0") -> str:
	"""Return the SUBDUE text of a graph or dataset; see :func:`write_subdue`."""
	data = as_dataset(data)
	maps = data.label_maps

	def name(part: Part, labels: frozenset[int]) -> str:
		if not labels:
			return _quote(unlabeled)
		(label,) = labels
		m = maps.get(part)
		return _quote(str(label if m is None else m.name(label)))

	lines = []
	for i, g in enumerate(data):
		_check(g, i)
		if not data.is_single:
			lines.append("XP")
		for v, s in enumerate(g.vertex_labels):
			lines.append(f"v {v + 1} {name(Part.VERTEX, s)}")
		for e in g.edges:
			if isinstance(e, UndirectedEdge):
				a, b = min(e.vertices), max(e.vertices)
				lines.append(f"u {a + 1} {b + 1} {name(e.part, e.labels)}")
			else:
				(a,), (b,) = e.tail, e.head
				lines.append(f"d {a + 1} {b + 1} {name(e.part, e.labels)}")
	return "\n".join(lines) + "\n"


def write_subdue(data: Graph | Dataset, dest: Dest, unlabeled: str = "0") -> None:
	"""Write a graph or dataset as a SUBDUE ``.g`` file.

	A collection is written as positive examples (``XP``). Edges are written
	as ``u`` or ``d``, never ``e``. Label names come from the dataset's label
	maps, or are the integers when there is none; elements of an unlabeled part
	get the label ``unlabeled``. Raises :class:`~itgm.errors.GraphTypeError` for
	hyperedges and multi-labels.
	"""
	if not isinstance(unlabeled, str) or not unlabeled:
		raise GraphError("unlabeled must be a non-empty string")
	text = format_subdue(data, unlabeled)
	with open_dest(dest) as f:
		f.write(text)

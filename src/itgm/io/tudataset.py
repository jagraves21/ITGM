"""Reader for the TU Dortmund graph-kernel datasets (MUTAG, PROTEINS, ...).

A dataset ``DS`` is a folder of text files (see https://chrsmrrs.github.io/datasets/):

* ``DS_A.txt``: one edge per line, ``row, col``, with node ids from 1 across
  the whole dataset. Each undirected edge appears in both directions; a loop
  appears once.
* ``DS_graph_indicator.txt``: line ``i`` is the graph id (from 1) of node ``i``.
* ``DS_node_labels.txt`` (optional): line ``i`` is the label of node ``i``.
* ``DS_edge_labels.txt`` (optional): line ``i`` is the label of the edge on
  line ``i`` of ``DS_A.txt``.

Other files (attributes, graph labels) are ignored.
"""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

from itgm.graphs import Dataset, Part, UndirectedEdge
from itgm.io._text import Assembler, Location, open_source, parse_int


def _lines(path: Path) -> list[tuple[int, list[str]]]:
	with open_source(path) as (f, _):
		out = []
		for number, raw in enumerate(f, 1):
			tokens = raw.replace(",", " ").split()
			if tokens:
				out.append((number, tokens))
		return out


def _column(path: Path) -> list[str]:
	loc = Location(str(path))
	values = []
	for number, tokens in _lines(path):
		if len(tokens) != 1:
			raise loc.error("expected one value per line", number)
		values.append(tokens[0])
	return values


def read_tudataset(folder: str | os.PathLike, name: str | None = None) -> Dataset:
	"""Read a TU Dortmund dataset as a collection :class:`Dataset`.

	``name`` defaults to the folder's name. Vertex and edge labels, when the
	files exist, become label names (strings) numbered in order of first
	appearance. Undirected edges are kept once.
	"""
	folder = Path(folder)
	name = name or folder.name
	path = {
		key: folder / f"{name}_{key}.txt"
		for key in ("A", "graph_indicator", "node_labels", "edge_labels")
	}
	asm = Assembler()

	indicator_loc = Location(str(path["graph_indicator"]))
	graph_of = []
	for i, value in enumerate(_column(path["graph_indicator"]), 1):
		indicator_loc.line = i
		graph_of.append(parse_int(value, indicator_loc, "the graph id") - 1)
	num_nodes = len(graph_of)
	if not num_nodes:
		raise indicator_loc.error("the dataset has no nodes", 0)
	local = []
	sizes: list[int] = []
	for node, gid in enumerate(graph_of):
		if gid != len(sizes) - 1:
			if gid != len(sizes):
				raise indicator_loc.error(
					f"graph ids must start at 1 and increase by 1, got {gid + 1}",
					node + 1,
				)
			sizes.append(0)
		local.append(sizes[gid])
		sizes[gid] += 1

	vlabels: list[list[frozenset[int]]] = [[frozenset()] * n for n in sizes]
	if path["node_labels"].exists():
		values = _column(path["node_labels"])
		if len(values) != num_nodes:
			raise Location(str(path["node_labels"])).error(
				f"{len(values)} labels for {num_nodes} nodes", 0
			)
		for node, value in enumerate(values):
			label = asm.label(Part.VERTEX, value)
			vlabels[graph_of[node]][local[node]] = frozenset({label})

	a_loc = Location(str(path["A"]))
	pairs = []
	for number, tokens in _lines(path["A"]):
		if len(tokens) != 2:
			raise a_loc.error("expected 'row, col'", number)
		r, c = (parse_int(t, a_loc, "a node id") for t in tokens)
		for v in (r, c):
			if not 1 <= v <= num_nodes:
				raise a_loc.error(f"node {v} does not exist", number)
		if graph_of[r - 1] != graph_of[c - 1]:
			raise a_loc.error(f"nodes {r} and {c} are in different graphs", number)
		pairs.append((number, r - 1, c - 1))

	elabels: list[str | None] = [None] * len(pairs)
	if path["edge_labels"].exists():
		values = _column(path["edge_labels"])
		if len(values) != len(pairs):
			raise Location(str(path["edge_labels"])).error(
				f"{len(values)} labels for {len(pairs)} edges", 0
			)
		elabels = list(values)

	forward = Counter(
		(r, c, lab) for (_, r, c), lab in zip(pairs, elabels, strict=True) if r < c
	)
	backward = Counter(
		(c, r, lab) for (_, r, c), lab in zip(pairs, elabels, strict=True) if r > c
	)
	if forward != backward:
		(r, c, _), *_ = (forward - backward) or (backward - forward)
		raise a_loc.error(
			f"the edge between nodes {r + 1} and {c + 1} is not listed in both "
			"directions (or with the same label both ways)",
			0,
		)

	edges: list[list[UndirectedEdge]] = [[] for _ in sizes]
	for (_, r, c), lab in zip(pairs, elabels, strict=True):
		if r > c:
			continue
		labels = () if lab is None else {asm.label(Part.UNDIRECTED, lab)}
		edges[graph_of[r]].append(UndirectedEdge({local[r], local[c]}, labels))

	for gid, n in enumerate(sizes):
		asm.add(n, vlabels[gid], edges[gid], f"{name}, graph {gid + 1}")
	return asm.build(single=False)

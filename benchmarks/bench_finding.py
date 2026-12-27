"""Time ``find_instances`` on patterns of different shapes in graphs of different types.

Usage::

    ITGM_FORCE_PURE=1 python benchmarks/bench_finding.py
    python benchmarks/bench_finding.py                    # the C++ backend
    python benchmarks/bench_finding.py --graphs tiny

It prints a Markdown table with the number of instances of each pattern and the median
time of ``--repeat`` runs (default 3) of finding them. ``grown-N`` is a pattern of ``N``
edges cut out of the data graph itself, so it has at least one instance there.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.compression import find_instances

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_compression import BACKEND, seconds  # noqa: E402
from bench_mining import random_graph  # noqa: E402
from make_graphs import make  # noqa: E402


def undirected(*pairs: tuple[int, int]) -> Graph:
	return Graph(max(map(max, pairs)) + 1, [UndirectedEdge(p) for p in pairs])


def grown(data: Graph, size: int, seed: int = 0) -> Graph:
	"""A connected pattern of ``size`` edges of ``data``, grown one random edge at a
	time."""
	rng = random.Random(seed)
	edges = [rng.randrange(data.num_edges())]
	while len(edges) < size:
		on = set().union(*(data.edges[e].all_vertices() for e in edges))
		around = {e for v in on for e in data.incident_edges(v)} - set(edges)
		if not around:
			break
		edges.append(rng.choice(sorted(around)))
	on = sorted(set().union(*(data.edges[e].all_vertices() for e in edges)))
	at = {v: x for x, v in enumerate(on)}

	def moved(edge):
		if isinstance(edge, UndirectedEdge):
			return UndirectedEdge([at[v] for v in edge.vertices], edge.labels)
		tail, head = ([at[v] for v in side] for side in (edge.tail, edge.head))
		return DirectedEdge(tail, head, edge.labels)

	labels = [data.vertex_labels[v] for v in on]
	return Graph(len(on), [moved(data.edges[e]) for e in edges], labels, data.alphabets)


PATH = undirected((0, 1), (1, 2), (2, 3), (3, 4))
SQUARE = undirected((0, 1), (1, 2), (2, 3), (0, 3))
CLIQUE = undirected(*((x, y) for y in range(4) for x in range(y)))
STAR = undirected(*((0, x) for x in range(1, 6)))

GRAPHS: dict[str, tuple[Callable[[], Graph], dict[str, Graph | int]]] = {
	"tiny": (lambda: random_graph(12, 16), {"path-5": PATH, "grown-3": 3}),
	"simple": (
		lambda: random_graph(1_000, 2_000),
		{"path-5": PATH, "square": SQUARE, "star-5": STAR},
	),
	"dense": (
		lambda: random_graph(100, 1_000),
		{"square": SQUARE, "clique-4": CLIQUE},
	),
	"labeled": (
		lambda: random_graph(10_000, 20_000, 10),
		{"grown-1": 1, "grown-4": 4, "grown-8": 8},
	),
	"directed": (lambda: make("directed", 1_000, 4), {"grown-3": 3, "grown-6": 6}),
	"multigraph": (lambda: make("multigraph", 1_000, 4), {"grown-3": 3, "grown-6": 6}),
	"hypergraph": (lambda: make("hypergraph", 1_000, 8), {"grown-2": 2, "grown-6": 6}),
	"general": (lambda: make("general", 1_000, 8), {"grown-1": 1, "grown-4": 4}),
}
"""The data graphs, and the patterns to find in each: a graph, or how many edges to
cut out."""


def main(argv: list[str] | None = None) -> None:
	parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	parser.add_argument("--graphs", nargs="+", choices=GRAPHS, default=[*GRAPHS][1:])
	parser.add_argument("--repeat", type=int, default=3)
	args = parser.parse_args(argv)
	print("| backend | graph | pattern | instances | seconds |")
	print("| --- | --- | --- | --- | --- |")
	for name in args.graphs:
		build, patterns = GRAPHS[name]
		data = build()
		for shape, pattern in patterns.items():
			if isinstance(pattern, int):
				pattern = grown(data, pattern)
			found = len(find_instances(data, pattern, limit=None))
			time = seconds(
				partial(find_instances, data, pattern, limit=None), args.repeat
			)
			print(
				f"| {BACKEND} | {name} | {shape} | {found} | {time:.2g} |", flush=True
			)


if __name__ == "__main__":
	main()

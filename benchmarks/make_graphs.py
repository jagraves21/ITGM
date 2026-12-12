"""Write the seeded benchmark graphs as .itgm files.

Usage: ``python benchmarks/make_graphs.py [--out DIR] [--sizes 10,100,...]``

Five families, each at every size (number of vertices) and average degree:

* ``simple``     -- undirected simple graphs.
* ``directed``   -- directed graphs without multiple arcs or loops.
* ``multigraph`` -- mixed multigraphs with loops, half the edges directed.
* ``hypergraph`` -- undirected hypergraphs with edges of 2 to 4 vertices and one
  of 4 labels on each vertex.
* ``general``    -- mixed multi-hypergraphs with loops and 1 to 3 of 8 labels on
  every vertex and edge.

A graph with n vertices and average degree d has n * d / 2 edges. Each file is
named ``<family>-n<n>-d<d>.itgm`` and is the same on every machine, since each
graph has its own seed.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections.abc import Callable
from pathlib import Path

from itgm import Alphabets, Dataset, DirectedEdge, Graph, UndirectedEdge
from itgm.io import write_dataset

HERE = Path(__file__).resolve().parent
SIZES = (10, 100, 1000)
DEGREES = (2, 8)


def _labels(rng: random.Random, size: int) -> frozenset[int]:
	return frozenset(rng.sample(range(size), rng.randint(1, 3)))


def _pairs(rng: random.Random, n: int, m: int, ordered: bool) -> list[tuple[int, int]]:
	"""m distinct pairs of distinct vertices (at most all of them)."""
	most = n * (n - 1) // (1 if ordered else 2)
	m = min(m, most)
	seen: set[tuple[int, int]] = set()
	out = []
	while len(out) < m:
		a, b = rng.randrange(n), rng.randrange(n)
		if a == b:
			continue
		key = (a, b) if ordered else (min(a, b), max(a, b))
		if key not in seen:
			seen.add(key)
			out.append(key)
	return out


def simple(rng: random.Random, n: int, m: int) -> Graph:
	return Graph(n, [UndirectedEdge(p) for p in _pairs(rng, n, m, ordered=False)])


def directed(rng: random.Random, n: int, m: int) -> Graph:
	return Graph(
		n, [DirectedEdge({a}, {b}) for a, b in _pairs(rng, n, m, ordered=True)]
	)


def multigraph(rng: random.Random, n: int, m: int) -> Graph:
	edges = []
	for _ in range(m):
		a, b = rng.randrange(n), rng.randrange(n)
		if rng.random() < 0.5:
			edges.append(UndirectedEdge({a, b}))
		else:
			edges.append(DirectedEdge({a}, {b}))
	return Graph(n, edges)


def hypergraph(rng: random.Random, n: int, m: int) -> Graph:
	edges = set()
	while len(edges) < m:
		edges.add(frozenset(rng.sample(range(n), min(n, rng.randint(2, 4)))))
	labels = [frozenset({rng.randrange(4)}) for _ in range(n)]
	return Graph(
		n,
		[UndirectedEdge(e) for e in sorted(edges, key=sorted)],
		labels,
		Alphabets(4, 0, 0),
	)


def general(rng: random.Random, n: int, m: int) -> Graph:
	def vertices() -> set[int]:
		return {rng.randrange(n) for _ in range(rng.randint(1, 3))}

	edges = []
	for _ in range(m):
		if rng.random() < 0.5:
			edges.append(UndirectedEdge(vertices(), _labels(rng, 8)))
		else:
			edges.append(DirectedEdge(vertices(), vertices(), _labels(rng, 8)))
	labels = [_labels(rng, 8) for _ in range(n)]
	return Graph(n, edges, labels, Alphabets(8, 8, 8))


FAMILIES: dict[str, Callable[[random.Random, int, int], Graph]] = {
	"simple": simple,
	"directed": directed,
	"multigraph": multigraph,
	"hypergraph": hypergraph,
	"general": general,
}


def file_name(family: str, n: int, degree: int) -> str:
	return f"{family}-n{n}-d{degree}.itgm"


def make(family: str, n: int, degree: int) -> Graph:
	seed = f"{family}-{n}-{degree}"
	return FAMILIES[family](random.Random(seed), n, n * degree // 2)


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument(
		"--out", type=Path, default=HERE / "graphs", help="folder for the graphs"
	)
	parser.add_argument(
		"--sizes",
		default=",".join(map(str, SIZES)),
		help="comma-separated numbers of vertices (default: %(default)s)",
	)
	args = parser.parse_args(argv)
	sizes = [int(s) for s in args.sizes.split(",")]
	args.out.mkdir(parents=True, exist_ok=True)
	for family in FAMILIES:
		for n in sizes:
			for degree in DEGREES:
				path = args.out / file_name(family, n, degree)
				write_dataset(Dataset(make(family, n, degree)), path)
				print(path, file=sys.stderr)
	return 0


if __name__ == "__main__":
	sys.exit(main())

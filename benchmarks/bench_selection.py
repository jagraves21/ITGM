"""Time ``select_instances`` on heavily overlapping instances.

Usage::

    python benchmarks/bench_selection.py

The data graphs are those of ``bench_compression.py`` (random simple graphs with
``n`` vertices and ``2n`` edges), and the candidates are all their paths with 3
vertices, about ``8n`` of them. It prints a Markdown table with, for each size and
method, the median time of ``--repeat`` runs (default 3), the number of instances
chosen and the length they give in the lossless mode.
"""

from __future__ import annotations

import argparse
import sys
from functools import partial
from pathlib import Path

from itgm import Graph, UndirectedEdge
from itgm.compression import Instance, compressed_length, select_instances

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_compression import planted, seconds  # noqa: E402

PATH = Graph(3, [UndirectedEdge((0, 1)), UndirectedEdge((1, 2))])


def paths(data: Graph) -> list[Instance]:
	"""Every path with 3 vertices of a simple graph."""
	out = []
	for v in range(data.num_vertices):
		at = [(min(data.edges[j].vertices - {v}), j) for j in data.incident_edges(v)]
		out += [Instance([a, v, b], [i, j]) for a, i in at for b, j in at if a < b]
	return out


def main(argv: list[str] | None = None) -> None:
	parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	parser.add_argument("--sizes", type=int, nargs="+", default=[100, 300, 1000])
	parser.add_argument("--repeat", type=int, default=3)
	args = parser.parse_args(argv)
	print("| vertices | candidates | method | seconds | chosen | L(D given H) |")
	print("| --- | --- | --- | --- | --- | --- |")
	for n in args.sizes:
		data, _, _ = planted(n)
		candidates = paths(data)
		none = compressed_length(data, PATH, [])
		print(f"| {n} | {len(candidates)} | no instances |  | 0 | {none} |")
		for method in ("greedy", "swaps", "auto"):
			run = partial(select_instances, data, PATH, candidates, method=method)
			s = run()
			print(
				f"| {n} | {len(candidates)} | {method} | "
				f"{seconds(run, args.repeat):.2g} | {len(s.instances)} | {s.length} |"
			)


if __name__ == "__main__":
	main()

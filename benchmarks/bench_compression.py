"""Time compression, L(D|H) and decompression on seeded graphs with planted
instances.

Usage::

    python benchmarks/bench_compression.py --out compression.csv
    python benchmarks/bench_compression.py --write benchmarks/graphs/planted
    python benchmarks/bench_compression.py --summary compression.csv

Each data graph is a random simple graph with ``n`` vertices and ``2n`` edges in
which ``n / 20`` disjoint copies of a 5-vertex pattern (a 4-cycle with a
pendant vertex) are planted. For each mode it times ``compress`` (which builds
the compressed graph), ``length`` (``compressed_length`` with ``check=False``,
which only counts) and ``checked length`` (the same with the instances
checked); for the lossless mode it also times ``decompress``. Each time is the
median of ``--repeat`` runs (default 5).

``--write`` times nothing and writes the graphs, for the C++ runner
``itgm-bench-compression``.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from collections import defaultdict
from functools import partial
from pathlib import Path

import itgm
from itgm import Graph, GraphBuilder, UndirectedEdge
from itgm.compression import Instance, Mode, compress, compressed_length
from itgm.io import write_graph, write_instances

sys.path.insert(0, str(Path(__file__).resolve().parent))
from timing import median  # noqa: E402

COLUMNS = ("backend", "operation", "mode", "vertices", "edges", "seconds")
PATTERN_EDGES = [(0, 1), (1, 2), (2, 3), (0, 3), (3, 4)]
PATH = Graph(3, [UndirectedEdge((0, 1)), UndirectedEdge((1, 2))])
"""The pattern of ``bench_selection.py``."""
BACKEND = "python" if itgm.backend == "python" else "python+cpp"


def planted(n: int, seed: int = 0) -> tuple[Graph, Graph, list[Instance]]:
	"""A random simple graph with planted, disjoint copies of the pattern."""
	rng = random.Random(seed)
	p = 5
	k = max(1, n // 20)
	b = GraphBuilder()
	b.add_vertices(n)
	order = list(range(n))
	rng.shuffle(order)
	used = set()
	instances = []
	for i in range(k):
		f = order[i * p : (i + 1) * p]
		edges = []
		for x, y in PATTERN_EDGES:
			u, v = sorted((f[x], f[y]))
			used.add((u, v))
			edges.append(b.add_edge([u, v]))
		instances.append(Instance(f, edges))
	while b.num_edges < 2 * n:
		u, v = sorted(rng.sample(range(n), 2))
		if (u, v) not in used:
			used.add((u, v))
			b.add_edge([u, v])
	pattern = Graph(p, [UndirectedEdge(e) for e in PATTERN_EDGES])
	return b.build(), pattern, instances


def seconds(run, repeat: int) -> float:
	times = []
	for _ in range(repeat):
		start = time.perf_counter()
		run()
		times.append(time.perf_counter() - start)
	return median(times)


def bench(sizes: list[int], repeat: int) -> list[dict]:
	rows = []
	for n in sizes:
		data, pattern, instances = planted(n)
		for mode in Mode:
			c = compress(data, pattern, instances, mode)
			args = (data, pattern, instances, mode)
			runs = {
				"compress": partial(compress, *args),
				"length": partial(compressed_length, *args, check=False),
				"checked length": partial(compressed_length, *args),
			}
			if mode is Mode.LOSSLESS:
				runs["decompress"] = c.decompress
			for op, run in runs.items():
				rows.append(
					{
						"backend": BACKEND,
						"operation": op,
						"mode": mode.value,
						"vertices": n,
						"edges": data.num_edges(),
						"seconds": seconds(run, repeat),
					}
				)
	return rows


def write(sizes: list[int], folder: Path) -> None:
	"""Write the graphs, the planted instances and the patterns to a folder."""
	folder.mkdir(parents=True, exist_ok=True)
	write_graph(PATH, folder / "path.itgm")
	for n in sizes:
		data, pattern, instances = planted(n)
		write_graph(pattern, folder / "pattern.itgm")
		write_graph(data, folder / f"planted-n{n}.itgm")
		write_instances(instances, folder / f"planted-n{n}.instances")


def summary(paths: list[Path]) -> str:
	"""A Markdown table: one row per graph size and mode, one column per
	operation and backend."""
	rows = []
	for path in paths:
		with path.open(newline="") as f:
			rows += list(csv.DictReader(f))
	ops = list(dict.fromkeys(f"{r['operation']} ({r['backend']})" for r in rows))
	table: dict[tuple, dict[str, str]] = defaultdict(dict)
	for r in rows:
		key = (int(r["vertices"]), int(r["edges"]), r["mode"])
		table[key][f"{r['operation']} ({r['backend']})"] = f"{float(r['seconds']):.3g}"
	head = ["vertices", "edges", "mode", *(f"{op} (s)" for op in ops)]
	lines = [
		"| " + " | ".join(head) + " |",
		"|" + "|".join(" --- " for _ in head) + "|",
	]
	for key in sorted(table):
		cells = [
			str(key[0]),
			str(key[1]),
			key[2],
			*(table[key].get(op, "") for op in ops),
		]
		lines.append("| " + " | ".join(cells) + " |")
	return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
	parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	parser.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 10000])
	parser.add_argument("--repeat", type=int, default=5)
	parser.add_argument("--out", type=Path, help="CSV file (default: stdout)")
	parser.add_argument("--summary", type=Path, nargs="+", metavar="CSV")
	parser.add_argument("--write", type=Path, metavar="FOLDER")
	args = parser.parse_args(argv)
	if args.write:
		write(args.sizes, args.write)
		return
	if args.summary:
		print(summary(args.summary))
		return
	rows = bench(args.sizes, args.repeat)
	out = args.out.open("w", newline="") if args.out else sys.stdout
	try:
		writer = csv.DictWriter(out, COLUMNS)
		writer.writeheader()
		writer.writerows(rows)
	finally:
		if args.out:
			out.close()


if __name__ == "__main__":
	main()

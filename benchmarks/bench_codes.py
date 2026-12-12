"""Time the graph codes of the Python API on the benchmark graphs.

Usage::

    python benchmarks/make_graphs.py
    ITGM_FORCE_PURE=1 python benchmarks/bench_codes.py --out python.csv
    python benchmarks/bench_codes.py --out python-cpp.csv   # the C++ backend
    build/benchmarks/itgm-bench-codes benchmarks/graphs > cpp.csv
    python benchmarks/bench_codes.py --summary python.csv python-cpp.csv cpp.csv

For each graph in the folder (default ``benchmarks/graphs``) it times, under the
graph's minimal type and the default code settings: the exact codeword length,
the theoretical length, the canonical form, encoding, and decoding. Each time is
the median of ``--repeat`` runs (default 5). The rows are labeled ``python``
on the pure-Python backend and ``python+cpp`` on the C++ backend; every run
starts from a graph without its C++ copy, so the times include making it (and
the first length of a graph is found in Python; see :mod:`itgm._cpp`). The
CSV columns are ``backend, operation, family, vertices, edges, seconds``;
``--summary`` turns CSV files into Markdown tables with the speed-ups over pure
Python.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from collections.abc import Callable
from pathlib import Path

import itgm
from itgm.codes import GraphCode
from itgm.codes.canonical import canonical_graph
from itgm.io import read_graph

sys.path.insert(0, str(Path(__file__).resolve().parent))
from timing import COLUMNS, median, read_rows, summary  # noqa: E402

HERE = Path(__file__).resolve().parent


BACKEND = "python" if itgm.backend == "python" else "python+cpp"


def seconds(run: Callable[[], object], repeat: int, g=None) -> float:
	times = []
	for _ in range(repeat):
		if g is not None:
			# Start from a fresh graph each time, as a single call would.
			g.__dict__.pop("_core_graph", None)
			g.__dict__.pop("_core_lengths", None)
		start = time.perf_counter()
		run()
		times.append(time.perf_counter() - start)
	return median(times)


def bench_file(path: Path, repeat: int, max_seconds: float) -> list[dict]:
	g = read_graph(path)
	code = GraphCode(g.minimal_type(), g.alphabets)
	bits = code.encode(g)
	family = path.stem.split("-")[0]
	ops: dict[str, Callable[[], object]] = {
		"length": lambda: code.length(g),
		"theoretical": lambda: code.length(g, theoretical=True),
		"canonical": lambda: canonical_graph(g),
		"encode": lambda: code.encode(g),
		"decode": lambda: code.decode(bits),
	}
	rows = []
	for op, run in ops.items():
		# One run first; a slow operation is timed once instead of repeat times.
		first = seconds(run, 1, g)
		t = first if first > max_seconds else seconds(run, repeat, g)
		rows.append(
			{
				"backend": BACKEND,
				"operation": op,
				"family": family,
				"vertices": g.num_vertices,
				"edges": len(g.edges),
				"seconds": f"{t:.6g}",
			}
		)
	return rows


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument(
		"graphs", nargs="?", type=Path, default=HERE / "graphs", help="graph folder"
	)
	parser.add_argument("--out", type=Path, help="CSV file (default: stdout)")
	parser.add_argument("--repeat", type=int, default=5, help="runs per time")
	parser.add_argument(
		"--max-vertices", type=int, help="skip graphs with more vertices than this"
	)
	parser.add_argument(
		"--max-seconds",
		type=float,
		default=10.0,
		help="time an operation once when one run takes longer (default: 10)",
	)
	parser.add_argument(
		"--summary",
		nargs="+",
		type=Path,
		metavar="CSV",
		help="print Markdown tables of these CSV files instead of timing",
	)
	args = parser.parse_args(argv)
	if args.summary:
		print(summary(read_rows(args.summary)))
		return 0
	files = sorted(args.graphs.glob("*.itgm"))
	if not files:
		parser.error(f"no .itgm files in {args.graphs}; run make_graphs.py first")
	out = args.out.open("w", newline="") if args.out else sys.stdout
	writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
	writer.writeheader()
	for path in files:
		n = int(path.stem.split("-n")[1].split("-")[0])
		if args.max_vertices is not None and n > args.max_vertices:
			continue
		print(path.name, file=sys.stderr)
		writer.writerows(bench_file(path, args.repeat, args.max_seconds))
		out.flush()
	if args.out:
		out.close()
	return 0


if __name__ == "__main__":
	sys.exit(main())

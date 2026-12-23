"""Time ``find_instances`` and ``select_instances`` on heavily overlapping instances.

Usage::

    ITGM_FORCE_PURE=1 python benchmarks/bench_selection.py
    python benchmarks/bench_selection.py                    # the C++ backend

The data graphs are those of ``bench_compression.py`` (random simple graphs with
``n`` vertices and ``2n`` edges), and the candidates are all their paths with 3
vertices, about ``8n`` of them. It prints a Markdown table with, for each size, the
median time of ``--repeat`` runs (default 3) of finding the candidates and of each
method, the number of instances chosen and the length they give in the lossless mode.
"""

from __future__ import annotations

import argparse
import sys
from functools import partial
from pathlib import Path

from itgm.compression import compressed_length, find_instances, select_instances

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_compression import BACKEND, PATH, planted, seconds  # noqa: E402


def main(argv: list[str] | None = None) -> None:
	parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	parser.add_argument("--sizes", type=int, nargs="+", default=[100, 300, 1000])
	parser.add_argument("--repeat", type=int, default=3)
	args = parser.parse_args(argv)
	print(
		"| backend | vertices | candidates | task | seconds | chosen | L(D given H) |"
	)
	print("| --- | --- | --- | --- | --- | --- | --- |")
	for n in args.sizes:
		data, _, _ = planted(n)
		candidates = find_instances(data, PATH)
		start = f"| {BACKEND} | {n} | {len(candidates)} |"
		find = seconds(partial(find_instances, data, PATH), args.repeat)
		print(f"{start} find | {find:.2g} |  |  |")
		none = compressed_length(data, PATH, [])
		print(f"{start} no instances |  | 0 | {none} |")
		for method in ("greedy", "swaps", "auto"):
			run = partial(select_instances, data, PATH, candidates, method=method)
			s = run()
			print(
				f"{start} {method} | {seconds(run, args.repeat):.2g} | "
				f"{len(s.instances)} | {s.length} |"
			)


if __name__ == "__main__":
	main()

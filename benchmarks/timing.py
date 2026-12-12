"""Shared pieces of the benchmark scripts: the CSV columns and the summary."""

from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from pathlib import Path

COLUMNS = ("backend", "operation", "family", "vertices", "edges", "seconds")
OPERATIONS = ("length", "theoretical", "canonical", "encode", "decode")


def read_rows(paths: list[Path]) -> list[dict[str, str]]:
	rows = []
	for path in paths:
		with path.open(newline="") as f:
			rows += list(csv.DictReader(f))
	return rows


def summary(rows: list[dict[str, str]]) -> str:
	"""A Markdown table per operation: seconds per backend and the speed-up."""
	backends = sorted({r["backend"] for r in rows}, key=lambda b: b != "python")
	table: dict[tuple, dict[str, float]] = defaultdict(dict)
	for r in rows:
		key = (r["operation"], r["family"], int(r["vertices"]), int(r["edges"]))
		table[key][r["backend"]] = float(r["seconds"])
	lines = []
	for op in OPERATIONS:
		keys = sorted(k for k in table if k[0] == op)
		if not keys:
			continue
		head = ["family", "vertices", "edges", *(f"{b} (s)" for b in backends)]
		speedup = {"python", "cpp"} <= set(backends)
		if speedup:
			head.append("speed-up")
		lines += [f"### {op}", "", "| " + " | ".join(head) + " |"]
		lines.append("|" + "|".join(" --- " for _ in head) + "|")
		for k in keys:
			times = table[k]
			cells = [k[1], str(k[2]), str(k[3])]
			cells += [f"{times[b]:.3g}" if b in times else "" for b in backends]
			if speedup:
				p, c = times.get("python"), times.get("cpp")
				cells.append(f"{p / c:.0f}x" if p and c else "")
			lines.append("| " + " | ".join(cells) + " |")
		lines.append("")
	return "\n".join(lines)


def median(times: list[float]) -> float:
	return statistics.median(times)

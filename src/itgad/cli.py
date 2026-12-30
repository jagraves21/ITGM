"""Look for anomalies: the places where a graph almost follows a pattern.

This is the second of two steps. First, itgm mine finds the pattern that compresses the
data best and saves it in a results folder:

    itgm mine DATA --output FOLDER

Then itgad reads the data and the best pattern, the norm, from that folder:

    itgad FOLDER

--pattern takes another pattern of the folder as the norm. With two files, itgad DATA
NORM, any graph can be the norm.

It prints the places where a label is another one or a part of the norm is missing,
and the extra edges at the places that have the norm, the most anomalous first. The
lowest score is the most anomalous: the cost of the changes times how often they
occur. If the data has several graphs, graph says which one a place is in, counting
from 0. Vertices and edges are numbered from 0, in file order. The vertices of a
missing part are the norm's, and all others are the data's.

The method is GBAD, graph-based anomaly detection, by William Eberle and Lawrence
Holder (Intelligent Data Analysis 11(6), 2007). This is an independent implementation,
not their software, which is called gbad. The costs and the score in bits are
additions to their method.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import fields
from pathlib import Path

from itgad.anomalies import KINDS, Anomaly, Findings, Score, find_anomalies
from itgad.changes import Change, ChangeKind, Costs
from itgad.errors import AnomalyError
from itgm._version import __version__
from itgm.cli.command import OK, execute
from itgm.cli.formats import STDIO, add_input_options, read_input
from itgm.cli.options import add_graph_option, table
from itgm.cli.patterns import (
	add_find_option,
	add_pattern_file_options,
	count,
	one_graph,
	one_pattern,
	read_patterns,
)
from itgm.errors import CompressionError, GraphError
from itgm.graphs import Dataset, Edge, Graph, LabelMaps, Part, UndirectedEdge
from itgm.mining import open_run

COSTS = {f.name.replace("_", "-"): f.name for f in fields(Costs)}


def _cost(text: str) -> tuple[str, float]:
	"""Parse ``KIND=X`` for ``--cost``."""
	kind, _, value = text.partition("=")
	if kind not in COSTS:
		raise argparse.ArgumentTypeError(
			f"expected KIND=X with one of {', '.join(COSTS)}, got {text!r}"
		)
	number = re.fullmatch(r"[0-9]+(\.[0-9]+)?|\.[0-9]+", value)
	if not number or not float(value):
		raise argparse.ArgumentTypeError(
			f"the cost must be a number above 0, got {value!r}"
		)
	return COSTS[kind], float(value)


def parser() -> argparse.ArgumentParser:
	"""The parser of ``itgad``."""
	p = argparse.ArgumentParser(
		prog="itgad",
		description=__doc__,
		formatter_class=argparse.RawDescriptionHelpFormatter,
	)
	p.add_argument("--version", action="version", version=f"itgad {__version__}")
	add_input_options(p, "data", "results folder of itgm mine, or data graph file")
	add_graph_option(p)
	p.add_argument(
		"pattern",
		metavar="NORM",
		nargs="?",
		help="graph file of the norm, if DATA is a graph file",
	)
	group = p.add_argument_group("norm")
	group.add_argument(
		"--pattern",
		dest="pattern_id",
		type=count,
		metavar="ID",
		help="the pattern of the results folder to use (default: the best one)",
	)
	add_pattern_file_options(group)

	group = p.add_argument_group("search")
	group.add_argument(
		"--kind",
		action="append",
		choices=KINDS,
		help="look only for this kind of anomaly; can be repeated (default: all)",
	)
	group.add_argument(
		"--max-changes",
		type=count,
		default=1,
		metavar="N",
		help="how many labels and edges of the norm may differ (default: %(default)s)",
	)
	group.add_argument(
		"--overlap",
		action="store_true",
		help="keep the places that share a vertex with one that has the norm",
	)
	add_find_option(group)

	group = p.add_argument_group("scores")
	group.add_argument(
		"--score",
		choices=[s.value for s in Score],
		default=Score.COST.value,
		help="multiply the frequency by the cost or by the length in bits "
		"(default: %(default)s)",
	)
	group.add_argument(
		"--cost",
		action="append",
		type=_cost,
		metavar="KIND=X",
		help="what a kind of change costs, by default 1; less makes it more anomalous. "
		f"KIND is {', '.join(COSTS)}; can be repeated",
	)
	group.add_argument(
		"--theoretical",
		action="store_true",
		help="do not round lengths up to whole bits",
	)
	group.add_argument(
		"--top",
		type=count,
		default=10,
		metavar="N",
		help="print only the first N of each list (default: %(default)s)",
	)
	return p


# -- reading ------------------------------------------------------------------------


def _from_folder(args: argparse.Namespace) -> tuple[str, Dataset, Graph, LabelMaps]:
	"""What the norm is, the data, the norm and the label names of a results folder."""
	path = Path(args.input)
	if args.input == STDIO or (path.exists() and not path.is_dir()):
		raise AnomalyError(
			"give a results folder of itgm mine, or a data graph and a norm"
		)
	with open_run(args.input) as run:
		if args.pattern_id is not None:
			best = run.pattern(args.pattern_id)
		else:
			with_edge = [p for p in run.top if p.graph.num_edges()]
			if not with_edge:
				raise AnomalyError("the folder has no pattern with an edge")
			best = with_edge[0]
		return f"pattern {best.id}", run.dataset, best.graph, run.label_maps


def _from_files(args: argparse.Namespace) -> tuple[str, Dataset, Graph, LabelMaps]:
	"""The same for a data graph file and the norm's."""
	if args.pattern_id is not None:
		raise AnomalyError("--pattern needs a results folder, not two files")
	if args.input == STDIO and args.pattern == STDIO:
		raise GraphError("only one of DATA and NORM can be - (standard input)")
	source = read_input(args)
	data = source if args.graph is None else Dataset(one_graph(source, args.graph))
	norm = one_pattern(read_patterns(args, source.alphabets, source.label_maps))
	return args.pattern, data, norm, source.label_maps


# -- printing -----------------------------------------------------------------------


def _number(x: float) -> str:
	return str(int(x)) if x == int(x) else f"{x:.6g}"


def _numbers(values: Sequence[int | None]) -> str:
	return " ".join("-" if v is None else str(v) for v in values)


class _Printer:
	"""Prints graphs and changes with the names of the labels, where they have any."""

	def __init__(self, data: Dataset, norm: Graph, maps: LabelMaps) -> None:
		self.data = data
		self.norm = norm
		self.maps = maps

	def label(self, part: Part, label: int) -> str:
		names = self.maps.get(part)
		has = names is not None and label < len(names)
		return str(names.name(label)) if has else str(label)

	def labels(self, part: Part, labels: frozenset[int]) -> str:
		return " ".join(self.label(part, x) for x in sorted(labels))

	def vertex(self, g: Graph, v: int) -> str:
		labels = self.labels(Part.VERTEX, g.vertex_labels[v])
		return f"vertex {v} : {labels}" if labels else f"vertex {v}"

	def edge(self, e: Edge) -> str:
		if isinstance(e, UndirectedEdge):
			line = _numbers(sorted(e.vertices))
		else:
			line = f"{_numbers(sorted(e.tail))} -> {_numbers(sorted(e.head))}"
		return f"{line} : {self.labels(e.part, e.labels)}" if e.labels else line

	def graph(self, g: Graph) -> list[str]:
		"""The norm's lines as in a .itgm file, but with names."""
		lines = []
		for v, labels in enumerate(g.vertex_labels):
			lines.append(f"v {v} {self.labels(Part.VERTEX, labels)}".rstrip())
		for e in g.edges:
			kind = "u" if isinstance(e, UndirectedEdge) else "d"
			lines.append(f"{kind} {self.edge(e)}")
		return lines

	def change(self, a: Anomaly, c: Change) -> str:
		if c.kind is ChangeKind.MISSING_VERTEX:
			return "missing " + self.vertex(self.norm, c.where)
		if c.kind is ChangeKind.MISSING_EDGE:
			return f"missing edge {c.where} ({self.edge(self.norm.edges[c.where])})"
		if c.kind is ChangeKind.EXTRA_VERTEX:
			return "extra " + self.vertex(self.data[a.graph], c.where)
		if c.kind is ChangeKind.EXTRA_EDGE:
			return (
				f"extra edge {c.where} ({self.edge(self.data[a.graph].edges[c.where])})"
			)
		if c.kind is ChangeKind.VERTEX_LABEL:
			what, part = f"vertex {a.vertices[c.where]}", Part.VERTEX
		else:
			what, part = f"edge {a.edges[c.where]}", self.norm.edges[c.where].part
		if c.found is None:
			return f"{what} has no {self.label(part, c.label)}"
		return f"{what} is {self.label(part, c.found)}, not {self.label(part, c.label)}"

	def anomalies(
		self, title: str, anomalies: Sequence[Anomaly], top: int
	) -> list[str]:
		"""A list of anomalies as a table."""
		several = len(self.data) > 1
		graph = ("graph",) if several else ()
		header = ("score", "kind", "frequency", "cost", "bits", *graph)
		header = (*header, "vertices", "changes")
		rows = [
			(
				_number(a.score),
				a.kind,
				str(a.frequency),
				_number(a.cost),
				_number(a.bits),
				*([str(a.graph)] if several else []),
				_numbers(a.vertices),
				"; ".join(self.change(a, c) for c in a.changes),
			)
			for a in anomalies[:top]
		]
		lines = ["", f"{title} ({len(rows)} of {len(anomalies)})"]
		return [*lines, *table([header, *rows])] if rows else lines


def _report(
	args: argparse.Namespace, what: str, found: Findings, p: _Printer
) -> list[str]:
	places = f"{found.num_instances} place{'s' * (found.num_instances != 1)}"
	if len(p.data) > 1:
		places += f" in {found.num_graphs} of {len(p.data)} graphs"
	vertices = sum(g.num_vertices for g in p.data)
	rows = [
		("norm", what),
		("found in", places),
		("covers", f"{found.num_covered} of {vertices} vertices"),
	]
	lines = [*table(rows), "", *p.graph(p.norm)]
	if args.score == Score.BITS.value:
		return lines + p.anomalies("anomalies", found.by_bits(), args.top)
	kinds = args.kind or KINDS
	if "changed" in kinds or "missing" in kinds:
		title = "changed and missing parts"
		lines += p.anomalies(title, found.anomalies, args.top)
	if "extra" in kinds:
		lines += p.anomalies("extra parts", found.extras, args.top)
	return lines


def run(args: argparse.Namespace) -> int:
	read = _from_folder if args.pattern is None else _from_files
	what, data, norm, maps = read(args)
	try:
		found = find_anomalies(
			data,
			norm,
			max_changes=args.max_changes,
			costs=Costs(**dict(args.cost or ())),
			score=args.score,
			overlap=args.overlap,
			theoretical=args.theoretical,
			limit=args.max_instances,
			kinds=args.kind or KINDS,
		)
	except (AnomalyError, CompressionError) as exc:
		if "more than" in str(exc):
			raise AnomalyError(f"{exc}; raise --max-instances") from None
		raise
	print("\n".join(_report(args, what, found, _Printer(data, norm, maps))))
	return OK


def main(argv: Sequence[str] | None = None) -> int:
	"""Run ``itgad``; return the exit status."""
	return execute(parser(), run, argv, AnomalyError)


if __name__ == "__main__":  # pragma: no cover
	sys.exit(main())

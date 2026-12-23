"""Options shared by the subcommands: the graph type, alphabets and code settings.

The graph type is given by flags that each turn on one feature, starting from
the input's minimal type (``encode`` and ``length``) or from a simple graph
(``decode``). The flags mirror the seven fields of
:class:`~itgm.graphs.graph_type.GraphType`, so :func:`type_flags` can print the
flags that rebuild any type.
"""

from __future__ import annotations

import argparse
from dataclasses import replace

from itgm.codes import (
	COUNT_CODES,
	INTEGER_CODES,
	CodeConfig,
	CountCode,
	GraphCode,
	IntegerCode,
)
from itgm.codes.canonical import CANONICAL_FORMS
from itgm.errors import GraphError
from itgm.graphs import (
	Alphabets,
	Dataset,
	Directedness,
	Graph,
	GraphType,
	Labeling,
	Part,
	UndirectedEdge,
)

_LABELINGS = {"single": Labeling.SINGLE, "multi": Labeling.MULTI}
_LABEL_FLAGS = {
	Part.VERTEX: "--vertex-labels",
	Part.UNDIRECTED: "--undirected-labels",
	Part.DIRECTED: "--directed-labels",
}


# -- graph type ---------------------------------------------------------------------


def add_type_options(parser: argparse.ArgumentParser, base: str) -> None:
	"""Add the flags that turn on graph type features.

	``base`` names the type the flags start from, for the help text.
	"""
	group = parser.add_argument_group(
		"graph type",
		f"Each flag turns on one feature of the type, starting from {base}.",
	)
	group.add_argument(
		"--directed",
		action="store_true",
		help="allow directed edges (with undirected edges present: mixed)",
	)
	group.add_argument(
		"--mixed", action="store_true", help="allow undirected and directed edges"
	)
	group.add_argument("--hyper", action="store_true", help="allow hyperedges")
	group.add_argument("--multi", action="store_true", help="allow parallel edges")
	group.add_argument("--loops", action="store_true", help="allow self-loops")
	for part, flag in _LABEL_FLAGS.items():
		what = "vertices" if part is Part.VERTEX else f"{part.value} edges"
		group.add_argument(
			flag,
			choices=list(_LABELINGS),
			metavar="{single,multi}",
			help=f"label {what} with one label (single) or a set of labels (multi)",
		)
	group.add_argument(
		"--general",
		action="store_true",
		help="the general type: every feature on, every part multi-labeled",
	)


def type_from_args(
	args: argparse.Namespace, base: GraphType, undirected_edges: bool
) -> GraphType:
	"""The smallest type that is at least ``base`` and has every feature asked for.

	``undirected_edges`` says whether the input has undirected edges. Without
	them, ``--directed`` gives a directed type rather than a mixed one.
	"""
	if args.general:
		return GraphType.general()
	d = base.directedness
	if args.mixed:
		d = Directedness.MIXED
	elif args.directed and d is Directedness.UNDIRECTED:
		d = Directedness.MIXED if undirected_edges else Directedness.DIRECTED
	flags = GraphType(
		directedness=d,
		hyper=args.hyper,
		multi=args.multi,
		loops=args.loops,
		**{
			f"{part.value}_labeling": _LABELINGS.get(
				getattr(args, f"{part.value}_labels"), Labeling.NONE
			)
			for part in Part
		},
	)
	base = replace(base, directedness=d)
	return base | flags


def type_flags(t: GraphType) -> list[str]:
	"""The flags that give ``t`` when they start from a simple graph."""
	flags = []
	if t.directedness is not Directedness.UNDIRECTED:
		flags.append(f"--{t.directedness.value}")
	flags.extend(
		f"--{name}" for name in ("hyper", "multi", "loops") if getattr(t, name)
	)
	for part, flag in _LABEL_FLAGS.items():
		labeling = t.labeling(part)
		if labeling is not Labeling.NONE:
			flags += [flag, labeling.name.lower()]
	return flags


# -- alphabets ----------------------------------------------------------------------


def parse_alphabets(text: str) -> Alphabets:
	"""Parse ``V,U,D``, the three alphabet sizes, for ``--alphabets``."""
	parts = text.split(",")
	if len(parts) != 3 or not all(p.strip().isdigit() for p in parts):
		raise argparse.ArgumentTypeError(
			f"expected three sizes V,U,D such as 2,0,0, got {text!r}"
		)
	v, u, d = (int(p) for p in parts)
	return Alphabets(v, u, d)


def add_alphabet_option(parser: argparse.ArgumentParser, required: bool) -> None:
	default = "" if required else " (default: the input's alphabets)"
	parser.add_argument(
		"--alphabets",
		type=parse_alphabets,
		required=required,
		metavar="V,U,D",
		help="sizes of the vertex, undirected edge and directed edge alphabets"
		+ default,
	)


def code_alphabets(data: Dataset, t: GraphType) -> Alphabets:
	"""The input's alphabets, with one label for each part that ``t`` labels anew."""
	sizes = {}
	for part in Part:
		size = data.alphabets.size(part)
		if t.labeling(part) is not Labeling.NONE:
			size = max(size, 1)
		sizes[part.value] = size
	return Alphabets(**sizes)


# -- code settings ------------------------------------------------------------------

_INTEGER = {c.name: c for c in INTEGER_CODES}
_COUNT = {c.name: c for c in COUNT_CODES}


def add_code_options(parser: argparse.ArgumentParser, canonical: bool) -> None:
	"""Add ``--integer-code``, ``--count-code`` and, if asked, ``--canonical``."""
	group = parser.add_argument_group("code settings")
	group.add_argument(
		"--integer-code",
		choices=list(_INTEGER),
		default=INTEGER_CODES[0].name,
		help="the code for every integer in the codeword (default: %(default)s)",
	)
	group.add_argument(
		"--count-code",
		choices=list(_COUNT),
		default=COUNT_CODES[0].name,
		help="the integer each matrix code sends for its number of ones, k, "
		"with n columns (default: %(default)s)",
	)
	if canonical:
		group.add_argument(
			"--canonical",
			choices=list(CANONICAL_FORMS),
			default="refined",
			help="the vertex and edge order of the codeword (default: %(default)s)",
		)


def config_from_args(args: argparse.Namespace) -> CodeConfig:
	integer: IntegerCode = _INTEGER[args.integer_code]
	count: CountCode = _COUNT[args.count_code]
	canonical = getattr(args, "canonical", "refined")
	return CodeConfig(count_code=count, canonical_form=canonical, integer_code=integer)


# -- graph selection ----------------------------------------------------------------


def add_graph_option(parser: argparse.ArgumentParser) -> None:
	parser.add_argument(
		"--graph",
		type=int,
		metavar="I",
		help="use only graph I of a file with several graphs, counting from 0",
	)


def select_graphs(
	data: Dataset, index: int | None, option: str = "--graph"
) -> list[tuple[int, Graph]]:
	"""``(index, graph)`` pairs: every graph, or only graph ``index``."""
	if index is None:
		return list(enumerate(data))
	if not 0 <= index < len(data):
		raise GraphError(
			f"{option} {index} is out of range: the input has {len(data)} graph"
			+ ("s" if len(data) != 1 else "")
		)
	return [(index, data[index])]


# -- the code for an input ----------------------------------------------------------


def input_code(
	args: argparse.Namespace, data: Dataset
) -> tuple[GraphCode, list[tuple[int, Graph]]]:
	"""The code that the options select for ``data``, and the graphs to code.

	The type starts from the dataset's minimal type and the alphabets from its
	alphabets, so every graph of the dataset uses the same code. The graphs are
	viewed as the type.
	"""
	undirected = any(isinstance(e, UndirectedEdge) for g in data for e in g.edges)
	t = type_from_args(args, data.minimal_type(), undirected)
	alphabets = args.alphabets or code_alphabets(data, t)
	code = GraphCode(t, alphabets, config_from_args(args))
	return code, [(i, g.as_type(t)) for i, g in select_graphs(data, args.graph)]


# -- printing numbers ---------------------------------------------------------------


def _precision(text: str) -> int:
	if not text.isdigit():
		raise argparse.ArgumentTypeError(f"expected an integer >= 0, got {text!r}")
	return int(text)


def add_precision_option(group: argparse._ArgumentGroup) -> None:
	group.add_argument(
		"--precision",
		type=_precision,
		default=3,
		metavar="N",
		help="decimal places of the theoretical length (default: %(default)s)",
	)


def table(rows: list[tuple[str, ...]]) -> list[str]:
	"""The lines of a table with aligned columns."""
	widths = [max(len(r[c]) for r in rows) for c in range(len(rows[0]))]
	return [
		"  ".join(cell.ljust(w) for cell, w in zip(r, widths, strict=True)).rstrip()
		for r in rows
	]

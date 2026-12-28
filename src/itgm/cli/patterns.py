"""Shared by the compression subcommands: the pattern, its instances and the mode.

The pattern is sent with the data's code, so it is read together with the data:
its labels are matched to the data's (by name where both have names) and it is
viewed as the data's type.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, replace

from itgm.cli.formats import (
	FORMATS,
	STDIO,
	add_input_options,
	detect,
	read_file,
	read_input,
)
from itgm.cli.options import (
	add_graph_option,
	code_alphabets,
	select_graphs,
	type_from_args,
)
from itgm.compression import (
	Instance,
	Method,
	Mode,
	Objective,
	collection_length,
	find_in_collection,
	select_in_collection,
)
from itgm.compression.collection import check_labels
from itgm.compression.find import FIND_LIMIT, count_distinct
from itgm.compression.instances import check_pattern
from itgm.errors import CompressionError, GraphError
from itgm.graphs import (
	Alphabets,
	Dataset,
	Graph,
	GraphType,
	Labeling,
	LabelMaps,
	Part,
	UndirectedEdge,
	match_labels,
)
from itgm.io import (
	read_collection_instances,
	read_instances,
	write_collection_instances,
	write_instances,
)
from itgm.io._text import Dest

# -- options ------------------------------------------------------------------------


def add_pattern_file_options(group: argparse._ArgumentGroup) -> None:
	"""Add the options for reading the pattern file."""
	group.add_argument(
		"--pattern-from",
		choices=list(FORMATS),
		metavar="FORMAT",
		help="pattern file's format, as for --from (default: from the extension)",
	)
	group.add_argument(
		"--pattern-labels",
		metavar="FILE",
		help="label names for an itgm pattern (default: the .labels file beside it)",
	)
	group.add_argument(
		"--pattern-graph",
		type=int,
		metavar="I",
		help="use only graph I of a pattern file with several, counting from 0",
	)


def add_data_and_pattern(parser: argparse.ArgumentParser) -> None:
	"""Add the data and pattern files and the options for reading them."""
	add_input_options(parser, "data", "data graph file, TU dataset folder, or -")
	add_graph_option(parser)
	parser.add_argument("pattern", metavar="PATTERN", help="pattern graph file, or -")
	add_pattern_file_options(parser.add_argument_group("pattern"))


def add_mode_option(parser: argparse.ArgumentParser, *more: str) -> None:
	parser.add_argument(
		"--mode",
		choices=[*(m.value for m in Mode), *more],
		default=Mode.LOSSLESS.value,
		help="how to compress (default: %(default)s)",
	)


def add_find_option(group: argparse._ArgumentGroup) -> None:
	group.add_argument(
		"--max-instances",
		type=count,
		default=FIND_LIMIT,
		metavar="N",
		help="stop with an error if the pattern has more instances "
		"(default: %(default)s)",
	)


def add_instance_options(parser: argparse.ArgumentParser) -> None:
	"""Add the options for finding, reading, choosing and saving instances."""
	group = parser.add_argument_group(
		"instances",
		"By default every instance of the pattern is found, and disjoint ones "
		"that make L(D|H) short are chosen.",
	)
	group.add_argument(
		"--instances",
		metavar="FILE",
		help="read the instances from an .instances file instead of finding them",
	)
	add_find_option(group)
	group.add_argument(
		"--method",
		choices=[m.value for m in Method],
		default=Method.AUTO.value,
		help="how to choose the instances (default: %(default)s)",
	)
	group.add_argument(
		"--objective",
		choices=[o.value for o in Objective],
		default=Objective.LENGTH.value,
		help="choose for the shortest length or the largest set (default: %(default)s)",
	)
	group.add_argument(
		"--limit",
		type=count,
		metavar="N",
		help="steps that the exact search may take",
	)
	group.add_argument(
		"--no-select",
		action="store_true",
		help="use every instance; an error if two overlap",
	)
	group.add_argument(
		"--save-instances",
		metavar="FILE",
		help="write the instances used to an .instances file (- for stdout)",
	)


def count(text: str) -> int:
	"""Parse an integer >= 0 for ``argparse``."""
	if not (text.isascii() and text.isdigit()):
		raise argparse.ArgumentTypeError(f"expected an integer >= 0, got {text!r}")
	return int(text)


# -- reading ------------------------------------------------------------------------


@dataclass(frozen=True)
class Inputs:
	"""The data graphs and the patterns, ready to compress."""

	graphs: tuple[Graph, ...]
	"""One graph, or all those of a collection."""
	type: GraphType
	label_maps: LabelMaps
	patterns: list[tuple[int, Graph]]
	"""``(index in the pattern file, pattern)`` pairs."""

	@property
	def data(self) -> Graph:
		"""The only data graph."""
		(graph,) = self.graphs
		return graph


def read_patterns(
	args: argparse.Namespace, alphabets: Alphabets, label_maps: LabelMaps
) -> list[tuple[int, Graph]]:
	"""The patterns, with their labels matched to the data's."""
	patterns = read_file(args.pattern, args.pattern_from, args.pattern_labels, args)
	# These formats number names in order of appearance, so without the data's
	# names their numbers say nothing about the data's labels.
	if detect(args.pattern, args.pattern_from).name != "itgm":
		for part in Part:
			if patterns.label_maps.get(part) and not label_maps.get(part):
				raise GraphError(
					f"the pattern's {part.value} labels have names but the data's "
					"do not, so they cannot be matched; give the data's names with "
					"--labels"
				)
	out = []
	for i, pattern in select_graphs(patterns, args.pattern_graph, "--pattern-graph"):
		single = Dataset(pattern, patterns.label_maps)
		try:
			out.append((i, match_labels(single, alphabets, label_maps)[0]))
		except GraphError as exc:
			which = f"pattern {i}" if len(patterns) > 1 else "the pattern"
			raise GraphError(f"{which} does not fit the data: {exc}") from None
	return out


def one_graph(data: Dataset, index: int | None) -> Graph:
	if index is None and len(data) > 1:
		raise GraphError(f"the data has {len(data)} graphs; pick one with --graph")
	return select_graphs(data, index or 0)[0][1]


def _view(pattern: Graph, data: Dataset, viewed: Graph, t: GraphType) -> Graph:
	"""``pattern`` as type ``t``, labeling only the parts that ``t`` labels anew in
	``data``."""
	was = data.minimal_type()
	has = pattern.minimal_type()
	present = {Part.VERTEX} | {
		Part.UNDIRECTED if isinstance(e, UndirectedEdge) else Part.DIRECTED
		for g in data
		for e in g.edges
	}
	for part in Part:
		if part not in present:
			continue
		mine, theirs = has.labeling(part), was.labeling(part)
		if part is Part.VERTEX:
			used = True
		else:
			used = any(e.part is part for e in pattern.edges)
		if used and (mine is Labeling.NONE) != (theirs is Labeling.NONE):
			what = "vertices" if part is Part.VERTEX else f"{part.value} edges"
			words = (
				("not labeled", "are")
				if mine is Labeling.NONE
				else ("labeled", "are not")
			)
			raise CompressionError(
				f"the pattern's {what} are {words[0]}, but the data's {words[1]}"
			)
	unlabeled = {
		f"{part.value}_labeling": Labeling.NONE
		for part in Part
		if has.labeling(part) is Labeling.NONE
	}
	check_pattern(pattern, viewed, replace(t, **unlabeled))
	return pattern.as_type(t)


def read_data_and_patterns(
	args: argparse.Namespace, collection: bool = False
) -> Inputs:
	"""Read the data and the patterns, viewed as the type the options give. There are
	no patterns if ``args.pattern`` is ``None``. Data with several graphs is an error
	unless ``--graph`` picks one or the command takes a ``collection``."""
	if args.input == STDIO and args.pattern == STDIO:
		raise GraphError("only one of DATA and PATTERN can be - (standard input)")
	source = read_input(args)
	if collection and args.graph is None:
		data = Dataset(source.graphs)
		check_labels(data)
	else:
		data = Dataset(one_graph(source, args.graph))
	undirected = any(isinstance(e, UndirectedEdge) for g in data for e in g.edges)
	t = type_from_args(args, data.minimal_type(), undirected)
	alphabets = getattr(args, "alphabets", None) or code_alphabets(source, t)
	graphs = tuple(
		Graph(g.num_vertices, g.edges, g.vertex_labels, alphabets)
		for g in (g.as_type(t) for g in data)
	)
	patterns = []
	found = []
	if args.pattern is not None:
		found = read_patterns(args, alphabets, source.label_maps)
	for i, pattern in found:
		try:
			patterns.append((i, _view(pattern, data, graphs[0], t)))
		except CompressionError as exc:
			where = f"pattern {i}: " if len(found) > 1 else ""
			raise CompressionError(f"{where}{exc}") from None
	return Inputs(graphs, t, source.label_maps, patterns)


def one_pattern(patterns: Sequence[tuple[int, Graph]]) -> Graph:
	if len(patterns) > 1:
		raise GraphError(
			f"the pattern file has {len(patterns)} graphs; pick one with "
			"--pattern-graph"
		)
	return patterns[0][1]


# -- instances ----------------------------------------------------------------------


Found = Sequence[Sequence[Instance]]
"""The instances in each data graph."""


@dataclass(frozen=True)
class Chosen:
	"""The instances to compress by, out of how many."""

	instances: Found
	compressed: tuple[int, ...]
	"""The data graphs that are compressed."""
	total: int
	how: str
	"""How they were chosen: ``best set``, ``greedy``, ``swaps`` or ``all``."""

	@property
	def used(self) -> int:
		"""How many instances the data is compressed by."""
		return sum(map(len, self.instances))


def candidates(args: argparse.Namespace, inputs: Inputs, pattern: Graph) -> Found:
	"""The instances in the ``--instances`` file, or every one in the data."""
	if args.instances is not None:
		if len(inputs.graphs) > 1:
			return read_collection_instances(args.instances, inputs.graphs, pattern)
		return [read_instances(args.instances, inputs.data, pattern)]
	try:
		return find_in_collection(inputs.graphs, pattern, limit=args.max_instances)
	except CompressionError as exc:
		if "more than" in str(exc):
			raise CompressionError(f"{exc}; raise --max-instances") from None
		raise


def choose(
	args: argparse.Namespace,
	inputs: Inputs,
	pattern: Graph,
	found: Found,
	mode: Mode,
	config,
	theoretical: bool = False,
) -> Chosen:
	"""Choose disjoint instances among ``found``, and the graphs to compress, as the
	options say."""
	total = sum(map(count_distinct, found))
	if args.no_select:
		# Checks that they are disjoint.
		collection_length(
			inputs.graphs, pattern, found, None, mode, inputs.type, config
		)
		used = range(len(found)) if len(found) == 1 else _having(found)
		return Chosen(found, tuple(used), total, "all")
	s = select_in_collection(
		inputs.graphs,
		pattern,
		found,
		mode,
		inputs.type,
		config,
		theoretical,
		check=False,
		method=args.method,
		objective=args.objective,
		limit=args.limit,
	)
	how = "best set" if s.optimal else s.method.value
	return Chosen(s.instances, s.compressed, total, how)


def _having(found: Found) -> list[int]:
	return [i for i, x in enumerate(found) if x]


def support(found: Found) -> int:
	"""How many graphs have an instance."""
	return len(_having(found))


def write_found(found: Found, dest: Dest) -> None:
	"""Write an instance file for one graph or a collection."""
	if len(found) == 1:
		write_instances(found[0], dest)
	else:
		write_collection_instances(found, dest)


def save_instances(args: argparse.Namespace, instances: Found) -> None:
	if args.save_instances is not None:
		import sys

		dest = sys.stdout if args.save_instances == STDIO else args.save_instances
		write_found(instances, dest)

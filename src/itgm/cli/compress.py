"""Print the codeword of a data graph compressed by a pattern's instances.

Its length is the L(D|H) that score prints. In the lossless modes decompress
rebuilds the data from it, given the pattern, the data's type flags and
alphabets (itgm info prints them), the mode and the code settings. --save-graph
also writes the compressed graph, in which each instance is one vertex labeled
Λ. The instances are found in the data, or read from a file with --instances. A
data file with several graphs gives one codeword for all of them, in which only the
graphs that the pattern makes shorter are compressed.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.formats import STDIO, detect, write_output
from itgm.cli.options import (
	add_alphabet_option,
	add_code_options,
	add_type_options,
	config_from_args,
)
from itgm.cli.patterns import (
	Chosen,
	Inputs,
	add_data_and_pattern,
	add_instance_options,
	add_mode_option,
	candidates,
	choose,
	one_pattern,
	read_data_and_patterns,
	save_instances,
)
from itgm.compression import (
	Mode,
	compress,
	compressed_label_maps,
	encode_collection,
)
from itgm.errors import GraphError
from itgm.graphs import Dataset, Graph

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_data_and_pattern(parser)
	add_mode_option(parser)
	add_instance_options(parser)
	group = parser.add_argument_group("output")
	group.add_argument(
		"--save-graph",
		metavar="FILE",
		help="write the compressed graph to FILE, in the format its extension names",
	)
	add_type_options(parser, "the data's minimal type")
	add_alphabet_option(parser, required=False)
	add_code_options(parser, canonical=True)


def run(args: argparse.Namespace) -> int:
	if STDIO in (args.save_graph, args.save_instances):
		raise GraphError("standard output holds the codeword; save to a file")
	fmt = None
	if args.save_graph is not None:
		fmt = detect(args.save_graph, None, writing=True)
	inputs = read_data_and_patterns(args, collection=True)
	pattern = one_pattern(inputs.patterns)
	config = config_from_args(args)
	mode = Mode.of(args.mode)
	found = candidates(args, inputs, pattern)
	chosen = choose(args, inputs, pattern, found, mode, config)
	word = encode_collection(
		inputs.graphs,
		pattern,
		chosen.instances,
		chosen.compressed,
		mode,
		inputs.type,
		config,
		check=False,
	)
	if fmt is not None:
		compressed = _graphs(inputs, pattern, chosen, mode)
	print(word)
	if fmt is not None:
		write_output(
			compressed,
			args.save_graph,
			fmt,
			vertex_label=args.vertex_label,
			edge_label=args.edge_label,
		)
	save_instances(args, chosen.instances)
	return OK


def _graphs(inputs: Inputs, pattern: Graph, chosen: Chosen, mode: Mode) -> Dataset:
	"""The compressed graph or graphs, with names for the new labels. A graph of a
	collection that is not compressed keeps all its vertices."""
	made = [
		compress(g, pattern, x, mode, inputs.type, check=False)
		for g, x in zip(inputs.graphs, chosen.instances, strict=True)
	]
	maps = compressed_label_maps(made[0].scheme, inputs.label_maps)
	if len(made) == 1:
		return Dataset(made[0].graph, maps)
	if any(compressed_label_maps(c.scheme, inputs.label_maps) != maps for c in made):
		raise GraphError(
			"the graphs need different port labels, so they cannot be saved in one "
			"file; pick one with --graph"
		)
	return Dataset([c.graph for c in made], maps)


main = script(sys.modules[__name__])

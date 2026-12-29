"""Rebuild data graphs from the codewords that compress prints.

Codewords are read as in decode. The receiver must know the pattern and the
code: --mode, the graph type flags (starting from a simple graph), --alphabets
and the code settings must match the ones used to compress. itgm info prints the
data's flags and alphabets. Only the lossless modes can be undone. The rebuilt
graph is the data with its vertices in another order; it is printed as .itgm, or
saved with --output. A compressed collection is one codeword, and --graphs says how
many graphs it holds.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.decode import add_codeword_options, decode_all
from itgm.cli.formats import STDIO, add_reading_options
from itgm.cli.options import (
	add_alphabet_option,
	add_code_options,
	add_type_options,
	config_from_args,
	type_from_args,
)
from itgm.cli.patterns import (
	add_mode_option,
	add_pattern_file_options,
	count,
	one_pattern,
	read_patterns,
)
from itgm.compression import Mode, decode_collection
from itgm.errors import CompressionError, GraphError
from itgm.graphs import GraphType, LabelMaps
from itgm.io import read_label_maps

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_codeword_options(parser).add_argument(
		"--graphs",
		type=count,
		default=1,
		metavar="N",
		help="how many graphs each codeword holds (default: %(default)s)",
	)
	group = parser.add_argument_group("pattern")
	group.add_argument(
		"--pattern",
		required=True,
		metavar="FILE",
		help="the pattern that the data was compressed by",
	)
	add_pattern_file_options(group)
	add_reading_options(group)
	add_mode_option(parser)
	add_type_options(parser, "a simple graph")
	add_alphabet_option(parser, required=True)
	add_code_options(parser, canonical=False)


def run(args: argparse.Namespace) -> int:
	mode = Mode.of(args.mode)
	if not mode.lossless:
		raise CompressionError(
			f"{mode.value} compression is lossy and cannot be undone"
		)
	if args.pattern == STDIO and not args.codewords and args.input in (None, STDIO):
		raise GraphError("the pattern and the codewords cannot both be standard input")
	t = type_from_args(args, GraphType.simple(), undirected_edges=False)
	maps = read_label_maps(args.labels) if args.labels is not None else LabelMaps()
	pattern = one_pattern(read_patterns(args, args.alphabets, maps))
	if not pattern.can_view_as(t):
		raise CompressionError(
			"the pattern does not fit the graph type; give the data's type flags"
		)
	pattern = pattern.as_type(t)
	config = config_from_args(args)
	decode_all(
		args,
		lambda word: decode_collection(
			word, args.graphs, pattern, t, args.alphabets, config, mode
		),
	)
	return OK


main = script(sys.modules[__name__])

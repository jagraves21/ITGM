"""Print the codeword of each graph in a file, one line per graph.

The code is the input's minimal type and alphabets, unless the graph type
flags or --alphabets ask for more; all graphs of a file use the same code. A
codeword is a string of 0s and 1s. With --parts, each graph's codeword is
printed as its named parts instead, one per line.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.formats import add_input_options, read_input
from itgm.cli.options import (
	add_alphabet_option,
	add_code_options,
	add_graph_option,
	add_type_options,
	input_code,
)

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_input_options(parser)
	add_graph_option(parser)
	parser.add_argument(
		"--parts",
		action="store_true",
		help="print each part of the codeword on its own line, with its name",
	)
	add_type_options(parser, "the input's minimal type")
	add_alphabet_option(parser, required=False)
	add_code_options(parser, canonical=True)


def run(args: argparse.Namespace) -> int:
	code, graphs = input_code(args, read_input(args))
	for n, (i, g) in enumerate(graphs):
		if not args.parts:
			print(code.encode(g))
			continue
		if len(graphs) > 1:
			print(("\n" if n else "") + f"graph {i}")
		parts = code.parts(g)
		width = max(len(name) for name, _ in parts)
		for name, bits in parts:
			print(f"{name:<{width}}  {bits}".rstrip())
	return OK


main = script(sys.modules[__name__])

"""Print every instance of a pattern in a data graph, as an instance file.

Each line starting with i lists the data vertices that play the pattern's
vertices, in order, then a colon and the data edges that play its edges.
Vertices and edges are numbered from 0, in file order. Instances may overlap;
score and compress choose among them, and read such a file with --instances. If the
data has several graphs, a line with graph and its number comes before the instances
in each.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.options import add_type_options
from itgm.cli.patterns import (
	add_data_and_pattern,
	add_find_option,
	candidates,
	one_pattern,
	read_data_and_patterns,
	write_found,
)

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_data_and_pattern(parser)
	add_find_option(parser.add_argument_group("instances"))
	parser.set_defaults(instances=None)
	add_type_options(parser, "the data's minimal type")


def run(args: argparse.Namespace) -> int:
	inputs = read_data_and_patterns(args, collection=True)
	pattern = one_pattern(inputs.patterns)
	write_found(candidates(args, inputs, pattern), sys.stdout)
	return OK


main = script(sys.modules[__name__])

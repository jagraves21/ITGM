"""Print the exact and theoretical codeword lengths of each graph in a file.

Lengths depend only on counts, so they need no canonical form and are fast on
large graphs. The exact length is the codeword's number of bits; the
theoretical length replaces each ceil(lg x) of a fixed-length or subset code
with lg x. The code is chosen as in encode.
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
	add_precision_option,
	add_type_options,
	input_code,
	table,
)

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_input_options(parser)
	add_graph_option(parser)
	group = parser.add_argument_group("output")
	only = group.add_mutually_exclusive_group()
	only.add_argument(
		"--exact", action="store_true", help="print only the exact length of each graph"
	)
	only.add_argument(
		"--theoretical",
		action="store_true",
		help="print only the theoretical length of each graph",
	)
	add_precision_option(group)
	add_type_options(parser, "the input's minimal type")
	add_alphabet_option(parser, required=False)
	add_code_options(parser, canonical=False)


def run(args: argparse.Namespace) -> int:
	code, graphs = input_code(args, read_input(args))
	rows = []
	for i, g in graphs:
		exact = str(code.length(g))
		theoretical = f"{code.length(g, theoretical=True):.{args.precision}f}"
		rows.append((str(i), exact, theoretical))
	if args.exact or args.theoretical:
		column = 1 if args.exact else 2
		for row in rows:
			print(row[column])
	elif len(rows) == 1:
		_, exact, theoretical = rows[0]
		print("\n".join(table([("exact", exact), ("theoretical", theoretical)])))
	else:
		print("\n".join(table([("graph", "exact", "theoretical"), *rows])))
	return OK


main = script(sys.modules[__name__])

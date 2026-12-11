"""Convert a graph file to another format.

Formats come from the file extensions, or from --from and --to:
itgm (.itgm), subdue (.g), gspan (.gspan), edgelist (.edges, .tsv, .csv),
tu (a TU Dortmund dataset folder, read only), and graphml (.graphml) and
gml (.gml), which need networkx. A .itgm file's label names are read from and
written to the .labels file beside it.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.formats import (
	FORMATS,
	add_input_options,
	detect,
	read_input,
	write_output,
)

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_input_options(parser)
	parser.add_argument("output", metavar="OUTPUT", help="output file, or - for stdout")
	group = parser.add_argument_group("output")
	group.add_argument(
		"--to",
		dest="to_format",
		choices=[f.name for f in FORMATS.values() if f.writable],
		help="output format (default: from the extension; itgm for stdout)",
	)
	group.add_argument(
		"--out-labels",
		metavar="FILE",
		help="where an itgm output's label names go "
		"(default: the .labels file beside it, when there are names)",
	)


def run(args: argparse.Namespace) -> int:
	data = read_input(args)
	fmt = detect(args.output, args.to_format, writing=True)
	write_output(
		data,
		args.output,
		fmt,
		labels=args.out_labels,
		vertex_label=args.vertex_label,
		edge_label=args.edge_label,
	)
	return OK


main = script(sys.modules[__name__])

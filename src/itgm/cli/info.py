"""Print a graph file's size, alphabets and minimal type.

The type line gives the flags that select the minimal type in encode, length
and decode; the alphabets line gives the value for --alphabets.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.formats import add_input_options, read_input
from itgm.cli.options import type_flags
from itgm.graphs import DirectedEdge

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_input_options(parser)


def run(args: argparse.Namespace) -> int:
	data = read_input(args)
	directed = sum(isinstance(e, DirectedEdge) for g in data for e in g.edges)
	undirected = sum(len(g.edges) for g in data) - directed
	a = data.alphabets
	flags = type_flags(data.minimal_type())
	rows = [
		("graphs", str(len(data))),
		("vertices", str(sum(g.num_vertices for g in data))),
		("edges", f"{undirected} undirected, {directed} directed"),
		("alphabets", f"{a.vertex},{a.undirected},{a.directed}"),
		("type", " ".join(flags) if flags else "simple (no flags)"),
	]
	for key, value in rows:
		print(f"{key:<10} {value}")
	return OK


main = script(sys.modules[__name__])

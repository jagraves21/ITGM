"""Command-line tools: ``itgm <command>`` and the scripts ``itgm-<command>``.

=====================  ====================================================
Command                Does
=====================  ====================================================
``convert``            converts between graph formats
``info``               prints sizes, alphabets and the minimal type's flags
``encode``             prints each graph's codeword
``length``             prints exact and theoretical codeword lengths
``decode``             decodes codewords back to graphs
``score``              prints the MDL score of patterns in a data graph
``compress``           prints the codeword of a graph compressed by a pattern
``decompress``         rebuilds graphs from lossless compressed codewords
``instances``          prints every instance of a pattern in a data graph
``mine``               finds the patterns that compress a data graph best
``results``            reads a results folder that ``mine`` saved
=====================  ====================================================

Run ``itgm <command> --help`` for the options; ``python -m itgm.cli`` runs
``itgm``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from itgm._version import __version__
from itgm.cli import (
	compress,
	convert,
	decode,
	decompress,
	encode,
	info,
	instances,
	length,
	mine,
	results,
	score,
)
from itgm.cli.command import execute

COMMANDS = {
	m.__name__.rsplit(".", 1)[1]: m
	for m in (
		convert,
		info,
		encode,
		length,
		decode,
		score,
		compress,
		decompress,
		instances,
		mine,
		results,
	)
}


def parser() -> argparse.ArgumentParser:
	"""The parser of ``itgm``, with one subparser per command."""
	p = argparse.ArgumentParser(
		prog="itgm",
		description="Information-Theoretic Graph Mining: graph codes and tools.",
	)
	p.add_argument("--version", action="version", version=f"itgm {__version__}")
	sub = p.add_subparsers(dest="command", metavar="COMMAND", required=True)
	for name, module in COMMANDS.items():
		summary = module.DESCRIPTION.split("\n", 1)[0]
		sp = sub.add_parser(
			name,
			help=summary,
			description=module.DESCRIPTION,
			formatter_class=argparse.RawDescriptionHelpFormatter,
		)
		module.configure(sp)
		sp.set_defaults(run=module.run, prog=f"itgm {name}")
	return p


def main(argv: Sequence[str] | None = None) -> int:
	"""Run ``itgm``; return the exit status."""
	p = parser()
	return execute(p, lambda args: args.run(args), argv)


__all__ = ["COMMANDS", "main", "parser"]

if __name__ == "__main__":  # pragma: no cover
	sys.exit(main())

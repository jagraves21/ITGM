"""Decode codewords back to graphs, and print or save them.

Codewords are strings of 0s and 1s; spaces in them are ignored. They come
from the arguments, from --input, or one per line on stdin (blank lines and
lines starting with # are skipped). The receiver must know the code, so the
graph type flags (starting from a simple graph) and --alphabets must match the
ones used to encode; itgm info prints them for a graph file. Decoded graphs
are in canonical order and are printed as .itgm, or saved with --output.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable

from itgm.cli.command import OK, script
from itgm.cli.formats import FORMATS, STDIO, detect, write_output
from itgm.cli.options import (
	add_alphabet_option,
	add_code_options,
	add_type_options,
	config_from_args,
	type_from_args,
)
from itgm.codes import GraphCode
from itgm.errors import CodeError, CompressionError, DecodeError
from itgm.graphs import Dataset, Graph, GraphType
from itgm.io import read_label_maps

DESCRIPTION = __doc__


def add_codeword_options(parser: argparse.ArgumentParser) -> argparse._ArgumentGroup:
	"""Add the codewords and the options for reading them and saving the graphs."""
	parser.add_argument(
		"codewords", nargs="*", metavar="CODEWORD", help="codewords to decode"
	)
	group = parser.add_argument_group("input and output")
	group.add_argument(
		"--input",
		metavar="FILE",
		help="read codewords from FILE, one per line (- for stdin)",
	)
	group.add_argument(
		"-o",
		"--output",
		default=STDIO,
		metavar="FILE",
		help="save the graphs to FILE (default: print them as .itgm)",
	)
	group.add_argument(
		"--to",
		dest="to_format",
		choices=[f.name for f in FORMATS.values() if f.writable],
		help="output format (default: from the extension; itgm for stdout)",
	)
	group.add_argument(
		"--labels",
		metavar="FILE",
		help="a .labels file whose names the decoded graphs get",
	)
	group.add_argument(
		"--out-labels",
		metavar="FILE",
		help="where an itgm output's label names go "
		"(default: the .labels file beside it, when there are names)",
	)
	return group


def configure(parser: argparse.ArgumentParser) -> None:
	add_codeword_options(parser)
	add_type_options(parser, "a simple graph")
	add_alphabet_option(parser, required=True)
	add_code_options(parser, canonical=False)


def _read_codewords(args: argparse.Namespace) -> list[str]:
	if args.codewords and args.input is not None:
		raise CodeError("give codewords as arguments or with --input, not both")
	if args.codewords:
		lines = args.codewords
	elif args.input is None or args.input == STDIO:
		lines = sys.stdin.read().splitlines()
	else:
		with open(args.input, encoding="utf-8") as f:
			lines = f.read().splitlines()
	words = []
	for line in lines:
		word = "".join(line.split())
		if not word or word.startswith("#"):
			continue
		if set(word) - {"0", "1"}:
			raise CodeError(f"a codeword may hold only 0s and 1s, got {line.strip()!r}")
		words.append(word)
	if not words:
		raise CodeError("no codewords to decode")
	return words


def decode_all(args: argparse.Namespace, decode: Callable[[str], list[Graph]]) -> None:
	"""Decode the codewords that the options name, and save the graphs that
	``decode`` finds in each."""
	fmt = detect(args.output, args.to_format, writing=True)
	words = _read_codewords(args)
	graphs = []
	for n, word in enumerate(words):
		try:
			graphs += decode(word)
		except (DecodeError, CompressionError) as exc:
			where = f"codeword {n}: " if len(words) > 1 else ""
			raise type(exc)(f"{where}{exc}") from None
	maps = read_label_maps(args.labels) if args.labels is not None else None
	data = Dataset(graphs[0] if len(graphs) == 1 else graphs, maps)
	write_output(data, args.output, fmt, labels=args.out_labels)


def run(args: argparse.Namespace) -> int:
	t = type_from_args(args, GraphType.simple(), undirected_edges=False)
	code = GraphCode(t, args.alphabets, config_from_args(args))
	decode_all(args, lambda word: [code.decode(word)])
	return OK


main = script(sys.modules[__name__])

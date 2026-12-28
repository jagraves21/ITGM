"""Print the MDL score of a pattern in a data graph: L(H) + L(D|H).

L(H) is the pattern's codeword length and L(D|H) that of the data compressed by
the pattern's instances; L(D) is the data's own length, and the ratio is the
total over L(D), so a pattern that compresses the data has a ratio below 1. The
instances are found in the data, or read from a file with --instances. A pattern
file with several graphs gives one row per pattern, and --mode all one row per
mode. Lengths are exact, in bits, unless --theoretical is given. The code is
chosen as in encode, from the data. If the data has several graphs, only those that
the pattern makes shorter are compressed; graphs tells how many have the pattern, and
compressed how many are compressed.
"""

from __future__ import annotations

import argparse
import sys

from itgm.cli.command import OK, script
from itgm.cli.options import (
	add_alphabet_option,
	add_code_options,
	add_precision_option,
	add_type_options,
	config_from_args,
	table,
)
from itgm.cli.patterns import (
	add_data_and_pattern,
	add_instance_options,
	add_mode_option,
	candidates,
	choose,
	one_pattern,
	read_data_and_patterns,
	save_instances,
	support,
)
from itgm.compression import Mode, collection_score
from itgm.errors import CompressionError

DESCRIPTION = __doc__


def configure(parser: argparse.ArgumentParser) -> None:
	add_data_and_pattern(parser)
	add_mode_option(parser, "all")
	add_instance_options(parser)
	group = parser.add_argument_group("output")
	group.add_argument(
		"--theoretical",
		action="store_true",
		help="choose instances by theoretical lengths, and print those",
	)
	add_precision_option(group)
	add_type_options(parser, "the data's minimal type")
	add_alphabet_option(parser, required=False)
	add_code_options(parser, canonical=False)


def run(args: argparse.Namespace) -> int:
	inputs = read_data_and_patterns(args, collection=True)
	config = config_from_args(args)
	modes = list(Mode) if args.mode == "all" else [Mode.of(args.mode)]
	if args.save_instances is not None:
		one_pattern(inputs.patterns)
		if len(modes) > 1:
			raise CompressionError("--save-instances needs one mode, not all")
	if args.instances is not None:
		one_pattern(inputs.patterns)
	several = len(inputs.patterns) > 1

	def bits(x: int | float) -> str:
		return f"{x:.{args.precision}f}" if args.theoretical else str(x)

	count = len(inputs.graphs)
	header = ("L(H)", "L(D|H)", "total", "L(D)", "ratio")
	if count > 1:
		header = ("graphs", "compressed", *header)
	header = ("instances", *header)
	rows = []
	for i, pattern in inputs.patterns:
		try:
			found = candidates(args, inputs, pattern)
			for mode in modes:
				chosen = choose(
					args, inputs, pattern, found, mode, config, args.theoretical
				)
				s = collection_score(
					inputs.graphs,
					pattern,
					chosen.instances,
					chosen.compressed,
					mode,
					inputs.type,
					config,
					args.theoretical,
					check=False,
				)
				graphs = (f"{support(found)} of {count}", str(len(chosen.compressed)))
				rows.append(
					(
						str(i),
						mode.value,
						f"{chosen.used} of {chosen.total}",
						*(graphs if count > 1 else ()),
						bits(s.pattern),
						bits(s.data),
						bits(s.total),
						bits(s.uncompressed),
						f"{s.ratio:.3f}",
					)
				)
		except CompressionError as exc:
			where = f"pattern {i}: " if several else ""
			raise CompressionError(f"{where}{exc}") from None
	if len(rows) == 1:
		row = rows[0]
		values = (f"{row[2]} ({chosen.how})", *row[3:])
		print("\n".join(table(list(zip(header, values, strict=True)))))
	else:
		start = 0 if several else 1
		stop = 2 if len(modes) > 1 else 1
		names = ("pattern", "mode")
		print(
			"\n".join(
				table(
					[
						(*names[start:stop], *header),
						*((*r[start:stop], *r[2:]) for r in rows),
					]
				)
			)
		)
	save_instances(args, chosen.instances)
	return OK


main = script(sys.modules[__name__])

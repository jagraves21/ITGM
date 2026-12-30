"""Find the patterns that compress a data graph or a collection best.

Every connected pattern is grown one edge or label at a time and scored by
L(H) + L(D|H), as itgm score does. The best ones are printed, next to L(D), if
they save bits. With --search beam only the best patterns of each size are grown
further, which is faster but can miss better ones. Without --max-size the search
stops by itself before a size that may not fit. With --search best-first,
depth-first or random one pattern is grown at a time, and the search stops
after --max-patterns; large patterns are reached early. With --initial-patterns
only patterns that contain one of those in a file are searched. DATA with several
graphs is searched as a whole, unless --graph picks one. With --output the
search uses the disk and saves its results to a new folder, which itgm results
reads; a run that was stopped goes on with --resume.
"""

from __future__ import annotations

import argparse
import sys
import warnings

from itgm.cli.command import OK, script
from itgm.cli.formats import add_input_options
from itgm.cli.options import (
	add_alphabet_option,
	add_code_options,
	add_graph_option,
	add_precision_option,
	add_type_options,
	config_from_args,
	table,
)
from itgm.cli.patterns import (
	add_mode_option,
	add_pattern_file_options,
	count,
	read_data_and_patterns,
)
from itgm.errors import MiningError
from itgm.graphs import Dataset
from itgm.mining import MiningResult, mine, resume
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.scoring import SELECTIONS, TWO_STAGE
from itgm.mining.settings import (
	BEAM,
	BEAM_WIDTH,
	DRAWS,
	MAX_PATTERNS,
	ONE_AT_A_TIME,
	RANDOM,
	RESCORE,
	SAVE_INSTANCES,
	SEARCHES,
)

DESCRIPTION = __doc__

_WITH_RESUME = {"resume", "max_size", "max_patterns", "max_disk", "precision"}
"""The options that can be given with ``--resume``."""

_UNITS = {"KB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}


def size_in_bytes(text: str) -> int:
	"""Parse a number of bytes such as ``500MB`` for ``argparse``."""
	number, unit = text.strip().upper(), 1
	if number[-2:] in _UNITS:
		number, unit = number[:-2].strip(), _UNITS[number[-2:]]
	try:
		value = int(float(number) * unit)
	except (ValueError, OverflowError):
		value = 0
	if value < 1:
		raise argparse.ArgumentTypeError(
			f"expected a size such as 2000000, 500MB or 20GB, got {text!r}"
		)
	return value


def configure(parser: argparse.ArgumentParser) -> None:
	add_input_options(parser, "data", "data graph file, TU dataset folder, or -")
	for action in parser._actions:
		if action.dest == "input":
			action.nargs, action.required = "?", False
	add_graph_option(parser)

	group = parser.add_argument_group("search")
	group.add_argument(
		"--top",
		type=count,
		default=10,
		metavar="K",
		help="how many patterns to report (default: %(default)s)",
	)
	group.add_argument(
		"--max-size",
		type=count,
		metavar="N",
		help="largest pattern: its edges, plus its labels beyond the first on each "
		"vertex and edge (default: as far as fits)",
	)
	group.add_argument(
		"--min-instances",
		type=count,
		default=2,
		metavar="N",
		help="disjoint instances that a pattern must have (default: %(default)s)",
	)
	group.add_argument(
		"--min-graphs",
		type=count,
		default=1,
		metavar="N",
		help="graphs of a collection that must have an instance of a pattern "
		"(default: %(default)s)",
	)
	group.add_argument(
		"--search",
		choices=list(SEARCHES),
		default=SEARCHES[0],
		help="breadth-first grows every pattern, and beam only the best of each size; "
		"best-first always grows the best pattern found so far, depth-first the best "
		"of those grown from the last one, and random the first one on a random walk "
		"to larger and larger patterns (default: %(default)s)",
	)
	group.add_argument(
		"--beam-width",
		type=count,
		metavar="N",
		help="how many patterns of each size a beam search grows further (default: "
		f"{BEAM_WIDTH})",
	)
	group.add_argument(
		"--max-patterns",
		type=count,
		metavar="N",
		help="how many patterns a best-first, depth-first or random search may find "
		f"(default: {MAX_PATTERNS} without --max-size, else no limit)",
	)
	group.add_argument(
		"--draws",
		type=count,
		metavar="N",
		help="how many patterns a random search draws at each step of a walk, to go to "
		f"the best of them; more is less random (default: {DRAWS})",
	)
	group.add_argument(
		"--seed",
		type=count,
		metavar="N",
		help="another number gives a random search other walks (default: 0)",
	)
	group.add_argument(
		"--selection",
		choices=list(SELECTIONS),
		default=SELECTIONS[0],
		help="how to choose the instances behind a score; two-stage uses greedy, "
		"then auto for the best of each size (default: %(default)s)",
	)
	group.add_argument(
		"--rescore",
		type=count,
		metavar="N",
		help="how many patterns of each size two-stage selection scores again with "
		"auto, at least as many as --top; more is slower (default: "
		f"{RESCORE}, or twice the beam width if that is more)",
	)
	group.add_argument(
		"--duplicates",
		choices=list(CHECKS),
		default="auto",
		help="how to recognize a pattern found before; does not change the result "
		"(default: %(default)s)",
	)
	group.add_argument(
		"--automorphisms",
		choices=list(AUTOMORPHISMS),
		default="canonical",
		help="where a pattern's symmetries come from; does not change the result "
		"(default: %(default)s)",
	)
	add_mode_option(parser)

	group = parser.add_argument_group("initial patterns")
	group.add_argument(
		"--initial-patterns",
		dest="pattern",
		metavar="FILE",
		help="start from the patterns in this file, or -, and find only patterns that "
		"contain one of them (default: start from every single vertex and edge)",
	)
	add_pattern_file_options(group)

	group = parser.add_argument_group("results")
	group.add_argument(
		"-o",
		"--output",
		metavar="FOLDER",
		help="search on the disk and save the results in this new folder "
		"(default: search in memory and save nothing)",
	)
	group.add_argument(
		"--save-instances",
		choices=SAVE_INSTANCES,
		default="chosen",
		help="which instances of the saved patterns to save (default: %(default)s)",
	)
	group.add_argument(
		"--extension-graph",
		action="store_true",
		help="save every pattern searched, not only the best, and which ones grow "
		"into which",
	)
	group.add_argument(
		"--combine",
		action="store_true",
		help="join the files that --save-instances all writes for each size",
	)
	group.add_argument(
		"--max-disk",
		type=size_in_bytes,
		metavar="SIZE",
		help="the most that the folder may take up, such as 500MB or 20GB "
		"(default: 10GB, or less if the disk has little space)",
	)
	group.add_argument(
		"--resume",
		metavar="FOLDER",
		help="go on with the stopped run in this folder, without DATA; only "
		"--max-disk and --max-size, or --max-patterns if one pattern is grown at a "
		"time, can be changed",
	)
	group.add_argument(
		"--theoretical",
		action="store_true",
		help="score by theoretical lengths, and print those",
	)
	add_precision_option(group)
	add_type_options(parser, "the data's minimal type")
	add_alphabet_option(parser, required=False)
	add_code_options(parser, canonical=False)
	parser.set_defaults(
		options={
			a.dest: (a.default, a.option_strings[-1] if a.option_strings else "DATA")
			for a in parser._actions
			if a.dest != "help"
		}
	)


def _search(args: argparse.Namespace) -> MiningResult:
	if args.resume is not None:
		for dest, (default, name) in args.options.items():
			if dest not in _WITH_RESUME and getattr(args, dest) != default:
				raise MiningError(
					f"{name} cannot be given with --resume: the folder has the data "
					"and the settings"
				)
		return resume(
			args.resume, args.max_size, args.max_disk, max_patterns=args.max_patterns
		)
	if args.input is None:
		raise MiningError("give a DATA file, or --resume with a folder")
	if args.output is None:
		for dest in ("save_instances", "extension_graph", "combine", "max_disk"):
			default, name = args.options[dest]
			if getattr(args, dest) != default:
				raise MiningError(f"{name} needs a folder to save to; add --output")
	if args.beam_width is not None and args.search != BEAM:
		raise MiningError("--beam-width needs --search beam")
	if args.max_patterns is not None and args.search not in ONE_AT_A_TIME:
		raise MiningError(
			"--max-patterns needs --search best-first, depth-first or random"
		)
	if args.search != RANDOM:
		for dest in ("draws", "seed"):
			if getattr(args, dest) is not None:
				raise MiningError(f"--{dest} needs --search random")
	if args.rescore is not None and args.selection != TWO_STAGE:
		raise MiningError("--rescore needs --selection two-stage")
	if args.pattern is None:
		for dest in ("pattern_from", "pattern_labels", "pattern_graph"):
			if getattr(args, dest) is not None:
				raise MiningError(f"{args.options[dest][1]} needs --initial-patterns")
	inputs = read_data_and_patterns(args, collection=True)
	# One graph is saved as a graph, not as a dataset of one.
	data = inputs.graphs if len(inputs.graphs) > 1 else inputs.graphs[0]
	return mine(
		Dataset(data, inputs.label_maps),
		top_k=args.top,
		max_size=args.max_size,
		min_instances=args.min_instances,
		duplicates=args.duplicates,
		automorphisms=args.automorphisms,
		selection=args.selection,
		rescore=args.rescore,
		mode=args.mode,
		graph_type=inputs.type,
		config=config_from_args(args),
		theoretical=args.theoretical,
		save_instances=args.save_instances,
		extension_graph=args.extension_graph,
		output=args.output,
		max_disk=args.max_disk,
		combine=args.combine,
		search=args.search,
		beam_width=args.beam_width,
		max_patterns=args.max_patterns,
		draws=args.draws,
		seed=args.seed,
		initial_patterns=[pattern for _, pattern in inputs.patterns] or None,
		min_graphs=args.min_graphs,
	)


def pattern_table(
	patterns, precision: int, ranks: bool = False, collection: bool = False
) -> list[str]:
	"""A table of patterns and their scores. For a ``collection``, it says how many
	graphs have each pattern."""

	def bits(x: int | float) -> str:
		return str(x) if isinstance(x, int) else f"{x:.{precision}f}"

	patterns = list(patterns)
	graphs = ("graphs",) if collection else ()
	bit_columns = ("L(H)", "L(D|H)", "total", "saved")
	header = ("pattern", "size", "instances", *graphs, *bit_columns)
	rows = [
		(
			str(p.id),
			str(p.size),
			str(p.num_instances),
			*([str(p.num_graphs)] if collection else []),
			bits(p.pattern_length),
			bits(p.data_length),
			bits(p.mdl),
			bits(p.bits_saved),
		)
		for p in patterns
	]
	if any(p.importance is not None for p in patterns):
		header = (*header, "importance")
		rows = [
			(*row, f"{p.importance:.6g}") for row, p in zip(rows, patterns, strict=True)
		]
	if any(p.hidden for p in patterns):
		header = (*header, "hidden")
		rows = [
			(*row, "yes" if p.hidden else "no")
			for row, p in zip(rows, patterns, strict=True)
		]
	if ranks:
		header = ("rank", *header)
		rows = [(str(i), *row) for i, row in enumerate(rows, 1)]
	return table([header, *rows])


def run(args: argparse.Namespace) -> int:
	folder = args.resume or args.output
	with warnings.catch_warnings(record=True) as caught:
		warnings.simplefilter("always")
		try:
			result = _search(args)
		except KeyboardInterrupt:
			hint = f"; go on with --resume {folder}" if folder else ""
			raise MiningError(f"interrupted{hint}") from None
	for w in caught:
		print(f"{args.prog}: warning: {w.message}", file=sys.stderr)
	total = result.uncompressed
	bits = total if isinstance(total, int) else f"{total:.{args.precision}f}"
	print(f"L(D) = {bits}")
	if result.patterns:
		collection = len(result._origin.data) > 1
		rows = pattern_table(result.patterns, args.precision, True, collection)
		print("\n".join(rows))
	else:
		print("no pattern saves bits")
	print(f"searched up to size {result.largest_size}: {result.stopped}")
	if result.complete and not result.exhaustive:
		width = result._origin.settings.beam_width
		print(f"beam width {width}: other patterns were not extended and may be better")
	if folder and not result.complete:
		more = "--max-disk SIZE"
		if result.stopped.startswith("it reached max_patterns"):
			more = "--max-patterns N"
		print(f"go on with: itgm mine --resume {folder} {more}")
	return OK


main = script(sys.modules[__name__])

"""Read the results folder that itgm mine --output wrote.

info prints the settings, the sizes that were searched and how many patterns and
instances each had. list prints a table of the saved patterns. show prints one
pattern: its graph, scores, parents and children, and its first instances.
export writes a pattern and its instances to files for the other commands.
combine joins the files with every instance into one. check compares every
checksum and makes sure that the files belong together.

All but combine also read the folder of a run that was stopped.
"""

from __future__ import annotations

import argparse
import sys
from itertools import islice

from itgm.cli.command import OK, script
from itgm.cli.mine import pattern_table
from itgm.cli.options import add_precision_option, table
from itgm.cli.patterns import count
from itgm.errors import MiningError
from itgm.io.native import graph_lines
from itgm.mining import Run, check_run, combine_run, open_run

DESCRIPTION = __doc__

SORTS = {
	"importance": lambda p: (-p.importance, p.mdl, p.size, p.id),
	"saved": lambda p: (-p.bits_saved, p.size, p.id),
	"total": lambda p: (p.mdl, p.size, p.id),
	"size": lambda p: (p.size, p.id),
	"instances": lambda p: (-p.num_instances, p.id),
	"id": lambda p: p.id,
}


def configure(parser: argparse.ArgumentParser) -> None:
	sub = parser.add_subparsers(dest="action", metavar="ACTION", required=True)

	def action(name: str, summary: str, pattern: bool = False):
		p = sub.add_parser(name, help=summary, description=f"{summary}.".capitalize())
		p.add_argument("folder", metavar="FOLDER", help="the results folder")
		if pattern:
			p.add_argument("pattern", metavar="ID", type=count, help="a pattern's ID")
		return p

	action("info", "print the settings and the sizes that were searched")

	p = action("list", "print a table of the saved patterns")
	p.add_argument(
		"--sort",
		choices=list(SORTS),
		help="the order; importance, saved and instances put the most first (default: "
		"importance if the search had a function for it, otherwise saved)",
	)
	p.add_argument("--limit", type=count, metavar="N", help="print only the first N")
	add_precision_option(p)

	p = action("show", "print one pattern", pattern=True)
	p.add_argument(
		"--limit",
		type=count,
		default=10,
		metavar="N",
		help="how many instances to print (default: %(default)s)",
	)
	add_precision_option(p)

	p = action("export", "write a pattern and its instances to files", pattern=True)
	p.add_argument(
		"-o",
		"--output",
		metavar="NAME",
		help="write NAME.itgm, NAME.instances and, with label names, NAME.labels "
		"(default: pattern-ID)",
	)
	p.add_argument(
		"--instances",
		choices=["chosen", "all"],
		help="which instances (default: all if they were saved)",
	)

	action("combine", "join the files with every instance into one")
	action("check", "check every checksum, and that the files belong together")


def _info(run: Run, args: argparse.Namespace) -> None:
	state = run.state
	if state != "running":
		state = f"{state}: {run.stopped}"
	elif run.unfinished:
		state = "not finished; it can be resumed"
	total = run.uncompressed
	rows = [
		("state", state),
		("run number", f"{run.number:016x}"),
		("L(D)", str(total)),
		("patterns saved", str(len(run))),
		*([("graphs", str(len(run.dataset)))] if run.collection else []),
		*((k.replace("-", " "), v) for k, v in run.settings.values().items()),
	]
	print("\n".join(table(rows)))
	print()
	sizes = [(str(i), str(p), str(n)) for i, (p, n) in enumerate(run.sizes)]
	print("\n".join(table([("size", "patterns", "instances"), *sizes])))


def _list(run: Run, args: argparse.Namespace) -> None:
	ranked = run.settings.importance
	if args.sort == "importance" and not ranked:
		raise MiningError("the search had no importance function to sort by")
	key = SORTS[args.sort or ("importance" if ranked else "saved")]
	patterns = sorted(run.patterns(), key=key)
	rows = pattern_table(
		patterns[: args.limit], args.precision, collection=run.collection
	)
	print("\n".join(rows))


def _show(run: Run, args: argparse.Namespace) -> None:
	p = run.pattern(args.pattern)
	print("\n".join(pattern_table([p], args.precision, collection=run.collection)))
	print()
	print("\n".join(graph_lines(p.graph)))
	if run.settings.extension_graph:
		print()
		for name, ids in (
			("parents", run.parents(p.id)),
			("children", run.children(p.id)),
		):
			print(" ".join([f"{name}:", *map(str, ids or ["none"])]))
	saved = run.settings.save_instances
	if saved == "none" and not run.unfinished:
		return
	what, found = "chosen instances", None
	if saved == "all":
		what, found = "instances", run.instances(p.id)
	else:
		found = run.chosen(p.id)
	shown = min(args.limit, len(found))
	print()
	print(f"{what} ({shown} of {len(found)}):")
	for i, instances in enumerate(run.joined.split(islice(found, shown))):
		if run.collection and instances:
			print(f"graph {i}")
		for x in instances:
			line = "i " + " ".join(map(str, x.vertices))
			if x.edges:
				line += " : " + " ".join(map(str, x.edges))
			print(line)


def _export(run: Run, args: argparse.Namespace) -> None:
	every = None if args.instances is None else args.instances == "all"
	path = args.output or f"pattern-{args.pattern}"
	for file in run.export(args.pattern, path, every):
		print(file)


_READERS = {"info": _info, "list": _list, "show": _show, "export": _export}


def run(args: argparse.Namespace) -> int:
	if args.action == "combine":
		if combine_run(args.folder):
			print("combined into all.instances.bin")
		else:
			print("nothing to combine")
		return OK
	if args.action == "check":
		problems = check_run(args.folder)
		if not problems:
			print("no problems found")
			return OK
		for problem in problems[:-1]:
			print(f"{args.prog}: error: {problem}", file=sys.stderr)
		raise MiningError(problems[-1])
	with open_run(args.folder) as opened:
		_READERS[args.action](opened, args)
	return OK


main = script(sys.modules[__name__])

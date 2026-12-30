"""Running a subcommand: parsing, error messages and exit statuses.

Every subcommand module defines ``DESCRIPTION``, ``configure(parser)`` and
``run(args)``. It runs as ``itgm <name>`` or as its own script ``itgm-<name>``.
Errors in the input print ``<prog>: error: <message>`` and exit with status 1;
command-line errors exit with status 2, as ``argparse`` does.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from types import ModuleType

from itgm.errors import CodeError, CompressionError, GraphError, MiningError

#: Exit statuses.
OK, FAILED, USAGE = 0, 1, 2


def new_parser(prog: str, module: ModuleType) -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		prog=prog,
		description=module.DESCRIPTION,
		formatter_class=argparse.RawDescriptionHelpFormatter,
	)
	module.configure(parser)
	parser.set_defaults(prog=prog)
	return parser


def execute(
	parser: argparse.ArgumentParser,
	run: Callable[[argparse.Namespace], int],
	argv: Sequence[str] | None,
	*errors: type[Exception],
) -> int:
	"""Parse ``argv`` and run; turn input errors, and any other ``errors`` given, into a
	message and status 1."""
	args = parser.parse_args(argv)
	expected = (GraphError, CodeError, CompressionError, MiningError, OSError)
	try:
		return run(args)
	except (*expected, *errors) as exc:
		message = exc.strerror if isinstance(exc, OSError) and exc.strerror else exc
		where = f"{exc.filename}: " if getattr(exc, "filename", None) else ""
		prog = getattr(args, "prog", parser.prog)
		print(f"{prog}: error: {where}{message}", file=sys.stderr)
		return FAILED
	except BrokenPipeError:  # pragma: no cover - e.g. piped into head
		return OK


def script(module: ModuleType) -> Callable[[Sequence[str] | None], int]:
	"""The ``main`` function of the standalone script ``itgm-<name>``."""
	name = module.__name__.rsplit(".", 1)[1]

	def main(argv: Sequence[str] | None = None) -> int:
		return execute(new_parser(f"itgm-{name}", module), module.run, argv)

	main.__doc__ = f"Run ``itgm-{name}``; return the exit status."
	return main

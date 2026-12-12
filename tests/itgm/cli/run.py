"""Running the command-line tools in-process, for the tests."""

import contextlib
import io
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

from itgm.cli import main as itgm_main

# Small graphs for the command-line tests, kept apart from the documentation's
# example graphs so that those can change freely.
EXAMPLES = Path(__file__).parent / "examples"
DOC_EXAMPLES = Path(__file__).parents[3] / "docs" / "examples"


class Result(NamedTuple):
	status: int
	out: str
	err: str


def run(
	argv: Sequence[str],
	stdin: str = "",
	main: Callable[[Sequence[str]], int] = itgm_main,
) -> Result:
	"""Run ``main(argv)``, with ``stdin`` as standard input; capture the output.

	argparse errors (status 2) raise ``SystemExit``; it becomes the status.
	"""
	out, err = io.StringIO(), io.StringIO()
	old_stdin = sys.stdin
	sys.stdin = io.StringIO(stdin)
	sys.stdin.name = "<stdin>"  # type: ignore[misc]  # as the real stdin is named
	try:
		with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
			try:
				status = main(list(argv))
			except SystemExit as exc:
				status = exc.code if isinstance(exc.code, int) else 1
	finally:
		sys.stdin = old_stdin
	return Result(status, out.getvalue(), err.getvalue())


def example(name: str) -> str:
	return str(EXAMPLES / f"{name}.itgm")


def doc_example(name: str) -> str:
	"""The graph file of one of the documentation's example graphs."""
	return str(DOC_EXAMPLES / name / f"{name}.itgm")

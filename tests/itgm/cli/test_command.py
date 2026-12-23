"""Tests for src/itgm/cli/command.py."""

import argparse

from itgm.cli.command import FAILED, OK, USAGE, execute
from itgm.errors import CodeError, CompressionError, GraphError
from tests.itgm.cli.run import run


def _parser():
	p = argparse.ArgumentParser(prog="tool")
	p.add_argument("--fail", choices=["graph", "code", "compression", "os"])
	return p


def _run(args):
	if args.fail == "graph":
		raise GraphError("bad graph")
	if args.fail == "code":
		raise CodeError("bad code")
	if args.fail == "compression":
		raise CompressionError("bad instances")
	if args.fail == "os":
		raise FileNotFoundError(2, "No such file or directory", "x.itgm")
	return OK


def test_statuses():
	assert (OK, FAILED, USAGE) == (0, 1, 2)


def test_success():
	assert run([], main=lambda argv: execute(_parser(), _run, argv)).status == OK


def test_errors_become_messages():
	main = lambda argv: execute(_parser(), _run, argv)  # noqa: E731
	r = run(["--fail", "graph"], main=main)
	assert (r.status, r.err) == (FAILED, "tool: error: bad graph\n")
	r = run(["--fail", "code"], main=main)
	assert (r.status, r.err) == (FAILED, "tool: error: bad code\n")
	r = run(["--fail", "compression"], main=main)
	assert (r.status, r.err) == (FAILED, "tool: error: bad instances\n")
	r = run(["--fail", "os"], main=main)
	assert (r.status, r.err) == (
		FAILED,
		"tool: error: x.itgm: No such file or directory\n",
	)


def test_usage_errors_exit_2():
	assert (
		run(["--fail", "nope"], main=lambda a: execute(_parser(), _run, a)).status
		== USAGE
	)

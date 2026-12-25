"""Tests for src/itgm/cli/__init__.py."""

from importlib.metadata import entry_points

import pytest

import itgm
from itgm.cli import COMMANDS, main
from tests.itgm.cli.run import example, run


def test_commands():
	assert list(COMMANDS) == [
		"convert",
		"info",
		"encode",
		"length",
		"decode",
		"score",
		"compress",
		"decompress",
		"instances",
		"mine",
		"results",
	]


def test_version():
	r = run(["--version"])
	assert r.status == 0
	assert r.out.strip() == f"itgm {itgm.__version__}"


def test_a_command_is_required():
	assert run([]).status == 2


def test_help_lists_every_command():
	r = run(["--help"])
	assert r.status == 0
	for name in COMMANDS:
		assert name in r.out


@pytest.mark.parametrize("name", list(COMMANDS))
def test_each_command_runs_under_itgm_and_alone(name):
	argv = [example("path")] if name in {"info", "encode", "length"} else ["--help"]
	both = run([name, *argv]), run(argv, main=COMMANDS[name].main)
	assert both[0].status == both[1].status == 0
	assert both[0].out.replace(f"itgm {name}", f"itgm-{name}") == both[1].out


def test_errors_name_the_command():
	r = run(["length", "no-such-file.itgm"])
	assert r.status == 1
	assert r.err.startswith("itgm length: error: no-such-file.itgm: ")
	r = run(["no-such-file.itgm"], main=COMMANDS["length"].main)
	assert r.err.startswith("itgm-length: error: ")


def test_console_scripts():
	"""pyproject.toml installs itgm and one itgm-<name> script per command."""
	scripts = {
		ep.name: ep.value
		for ep in entry_points(group="console_scripts")
		if ep.name.startswith("itgm")
	}
	expected = {"itgm": "itgm.cli:main"} | {
		f"itgm-{name}": f"itgm.cli.{name}:main" for name in COMMANDS
	}
	assert scripts == expected
	assert main is not None

"""Tests for src/itgm/cli/patterns.py: the shared options (the commands' own tests
cover the rest)."""

import argparse

import pytest

from itgm.cli.formats import FORMATS
from itgm.cli.patterns import add_pattern_file_options, count


def test_count():
	assert count("12") == 12
	for bad in ("-1", "x", "", "²"):
		with pytest.raises(argparse.ArgumentTypeError):
			count(bad)


def test_every_format_can_be_a_pattern():
	p = argparse.ArgumentParser()
	add_pattern_file_options(p.add_argument_group("pattern"))
	for name in FORMATS:
		assert p.parse_args(["--pattern-from", name]).pattern_from == name

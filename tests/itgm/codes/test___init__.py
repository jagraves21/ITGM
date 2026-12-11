"""Tests for src/itgm/codes/__init__.py."""

import itgm.codes


def test_public_names_are_exported():
	for name in itgm.codes.__all__:
		assert hasattr(itgm.codes, name), name

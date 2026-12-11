"""Tests for src/itgm/errors.py."""

from itgm.errors import FormatError, GraphError, GraphTypeError


def test_hierarchy():
	assert issubclass(GraphError, ValueError)
	assert issubclass(GraphTypeError, GraphError)
	assert issubclass(FormatError, GraphError)

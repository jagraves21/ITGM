"""Tests for the backend API (src/itgm/_pure/__init__.py and its C++ twin).

These run against every backend through the ``backend`` fixture, so the
pure-Python and C++ implementations are held to the same expectations.
"""

import itgm


def test_version_matches_package(backend):
	assert backend.version() == itgm.__version__

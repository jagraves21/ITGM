"""Runs the tests of the search with both backends."""

import pytest

from itgm import _backend
from tests.conftest import load_backend


@pytest.fixture(scope="module", params=_backend.BACKENDS)
def each_backend(request):
	"""Makes each backend the active one in turn. It is for a whole module, because
	Hypothesis tests cannot use a fixture for a single test."""
	before = _backend.active()
	module = load_backend(request.param)
	_backend.activate(module)
	yield module
	_backend.activate(before)

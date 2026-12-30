"""Run every test of itgad with both backends."""

import pytest

from itgm import _backend
from tests.conftest import load_backend


@pytest.fixture(params=_backend.BACKENDS, autouse=True, scope="module")
def active_backend(request):
	"""Make one backend active for a whole module."""
	before = _backend.active()
	_backend.activate(load_backend(request.param))
	yield request.param
	_backend.activate(before)

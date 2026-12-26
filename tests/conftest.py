"""Shared pytest configuration.

* ``backend`` fixture: tests that request it run once per backend ("cpp" and
  "python"). The C++ run is skipped if the extension was not built, unless
  ITGM_REQUIRE_CPP=1, in which case a missing extension is a test failure.
* Hypothesis is configured to stay light so the default test run is fast.
"""

import os
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

from itgm import _backend

VECTORS_DIR = Path(__file__).parent / "vectors"

settings.register_profile(
	"default",
	max_examples=50,
	deadline=None,
	suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile("thorough", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))


def load_backend(name):
	"""The module implementing the backend ``name``, or skip the test without it."""
	try:
		return _backend.load(name)
	except ImportError:
		if name == "cpp" and os.environ.get("ITGM_REQUIRE_CPP", "") not in {"", "0"}:
			pytest.fail("ITGM_REQUIRE_CPP is set but itgm._core cannot be imported")
		pytest.skip(f"{name} backend not available")


@pytest.fixture(params=_backend.BACKENDS)
def backend(request):
	"""The module implementing one backend; parametrized over all backends."""
	return load_backend(request.param)


@pytest.fixture
def vectors_dir() -> Path:
	"""Directory holding the JSON test vectors shared with the C++ tests."""
	return VECTORS_DIR

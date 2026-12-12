"""Backend selection.

itgm ships two interchangeable backends with the same API:

* ``"cpp"``    -- ``itgm._cpp``, which calls the compiled extension module
  ``itgm._core``.
* ``"python"`` -- the pure-Python package ``itgm._pure``.

The C++ backend is used when it was built and can be imported. Otherwise the
pure-Python backend is used and a one-time warning is issued. Setting the
environment variable ``ITGM_FORCE_PURE=1`` selects the pure-Python backend
without a warning; ``ITGM_REQUIRE_CPP=1`` makes a missing C++ backend an error.

Importing :mod:`itgm` chooses the backend once; the public API then calls the
functions of :func:`active`.
"""

from __future__ import annotations

import importlib
import os
import warnings
from types import ModuleType

BACKENDS = ("cpp", "python")

_MODULES = {"cpp": "itgm._cpp", "python": "itgm._pure"}

_active: ModuleType | None = None


def _env_flag(name: str) -> bool:
	return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def load(name: str) -> ModuleType:
	"""Import and return the module implementing backend ``name``.

	Raises ``ImportError`` if the backend is not available (for example, the
	C++ extension was not built) and ``ValueError`` for an unknown name.
	"""
	if name not in _MODULES:
		raise ValueError(f"unknown backend {name!r}; expected one of {BACKENDS}")
	return importlib.import_module(_MODULES[name])


def available() -> tuple[str, ...]:
	"""Return the names of the backends that can be imported."""
	names = []
	for name in BACKENDS:
		try:
			load(name)
		except ImportError:
			continue
		names.append(name)
	return tuple(names)


def select() -> tuple[str, ModuleType]:
	"""Choose the active backend according to the rules in the module docstring."""
	if _env_flag("ITGM_FORCE_PURE"):
		if _env_flag("ITGM_REQUIRE_CPP"):
			raise RuntimeError(
				"ITGM_FORCE_PURE and ITGM_REQUIRE_CPP cannot both be set"
			)
		return "python", load("python")
	try:
		return "cpp", load("cpp")
	except ImportError as exc:
		if _env_flag("ITGM_REQUIRE_CPP"):
			raise ImportError(
				"ITGM_REQUIRE_CPP is set but the itgm C++ extension is not available"
			) from exc
		warnings.warn(
			"itgm C++ extension not available; using the slower pure-Python backend. "
			"Set ITGM_FORCE_PURE=1 to silence this warning.",
			RuntimeWarning,
			stacklevel=3,
		)
		return "python", load("python")


def activate(module: ModuleType) -> None:
	"""Make ``module`` the backend that the public API calls."""
	global _active
	_active = module


def active() -> ModuleType:
	"""The backend module that the public API calls (chosen on first use)."""
	if _active is None:
		activate(select()[1])
	assert _active is not None
	return _active

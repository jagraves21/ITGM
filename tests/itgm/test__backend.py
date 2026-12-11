"""Tests for src/itgm/_backend.py."""

import warnings

import pytest

from itgm import _backend


def test_python_backend_always_available():
	assert "python" in _backend.available()


def test_unknown_backend_rejected():
	with pytest.raises(ValueError):
		_backend.load("fortran")


def test_force_pure(monkeypatch):
	monkeypatch.setenv("ITGM_FORCE_PURE", "1")
	monkeypatch.delenv("ITGM_REQUIRE_CPP", raising=False)
	with warnings.catch_warnings():
		warnings.simplefilter("error")  # forcing pure must not warn
		name, module = _backend.select()
	assert name == "python"
	assert module is _backend.load("python")


def test_force_pure_and_require_cpp_conflict(monkeypatch):
	monkeypatch.setenv("ITGM_FORCE_PURE", "1")
	monkeypatch.setenv("ITGM_REQUIRE_CPP", "1")
	with pytest.raises(RuntimeError):
		_backend.select()


def test_fallback_warns_when_cpp_missing(monkeypatch):
	monkeypatch.delenv("ITGM_FORCE_PURE", raising=False)
	monkeypatch.delenv("ITGM_REQUIRE_CPP", raising=False)
	real_load = _backend.load

	def fake_load(name):
		if name == "cpp":
			raise ImportError("simulated missing extension")
		return real_load(name)

	monkeypatch.setattr(_backend, "load", fake_load)
	with pytest.warns(RuntimeWarning, match="pure-Python"):
		name, _ = _backend.select()
	assert name == "python"


def test_require_cpp_errors_when_cpp_missing(monkeypatch):
	monkeypatch.delenv("ITGM_FORCE_PURE", raising=False)
	monkeypatch.setenv("ITGM_REQUIRE_CPP", "1")
	real_load = _backend.load

	def fake_load(name):
		if name == "cpp":
			raise ImportError("simulated missing extension")
		return real_load(name)

	monkeypatch.setattr(_backend, "load", fake_load)
	with pytest.raises(ImportError, match="ITGM_REQUIRE_CPP"):
		_backend.select()

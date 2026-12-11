"""Tests for src/itgm/__init__.py."""

import re

import itgm


def test_backend_is_known():
	assert itgm.backend in ("cpp", "python")


def test_version_is_semver_like():
	assert re.fullmatch(r"\d+\.\d+\.\d+", itgm.__version__)

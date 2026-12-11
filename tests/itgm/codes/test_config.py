"""Tests for src/itgm/codes/config.py."""

import pytest

from itgm.codes.config import CodeConfig
from itgm.codes.matrix import GammaKMinusNPlus1, GammaKPlus1
from itgm.errors import CodeError


def test_default_count_code():
	assert CodeConfig().count_code == GammaKMinusNPlus1()


def test_choose_count_code():
	assert CodeConfig(GammaKPlus1()).count_code == GammaKPlus1()


def test_rejects_non_count_code():
	with pytest.raises(CodeError):
		CodeConfig("gamma")


def test_hashable():
	assert hash(CodeConfig()) == hash(CodeConfig())


def test_canonical_form():
	assert CodeConfig().canonical_form == "refined"
	assert CodeConfig(canonical_form="lexmin").canonical_form == "lexmin"
	with pytest.raises(CodeError):
		CodeConfig(canonical_form="nauty")

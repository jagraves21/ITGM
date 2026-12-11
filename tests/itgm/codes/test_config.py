"""Tests for src/itgm/codes/config.py."""

import pytest

from itgm.codes.config import CodeConfig
from itgm.codes.integers import EliasDelta, EliasOmega
from itgm.codes.matrix import KMinusNPlus1, KPlus1
from itgm.errors import CodeError


def test_default_count_code():
	assert CodeConfig().count_code == KMinusNPlus1()


def test_choose_count_code():
	assert CodeConfig(KPlus1()).count_code == KPlus1()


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


def test_integer_code():
	assert CodeConfig().integer_code == EliasDelta()
	assert CodeConfig(integer_code=EliasOmega()).integer_code == EliasOmega()
	with pytest.raises(CodeError):
		CodeConfig(integer_code="delta")

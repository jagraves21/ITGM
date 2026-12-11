"""Tests for src/itgm/codes/integers.py."""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.integers import (
	ceil_lg,
	gamma_decode,
	gamma_encode,
	gamma_length,
	quasi_uniform_decode,
	quasi_uniform_encode,
	quasi_uniform_length,
	uniform_decode,
	uniform_encode,
	uniform_length,
)
from itgm.errors import CodeError, DecodeError


def bits_of(fn, *args) -> str:
	w = BitWriter()
	fn(w, *args)
	return str(w.bits())


def test_ceil_lg():
	assert [ceil_lg(n) for n in range(1, 10)] == [0, 1, 2, 2, 3, 3, 3, 3, 4]
	with pytest.raises(CodeError):
		ceil_lg(0)


class TestGamma:
	def test_thesis_examples(self):
		# Ch 3: gamma(9) = 0001001; gamma(1) = 1; gamma(4) = 00100.
		assert bits_of(gamma_encode, 9) == "0001001"
		assert bits_of(gamma_encode, 1) == "1"
		assert bits_of(gamma_encode, 4) == "00100"

	@given(st.lists(st.integers(1, 10**30), min_size=1, max_size=8))
	def test_concatenation_round_trip(self, values):
		w = BitWriter()
		for v in values:
			gamma_encode(w, v)
		assert len(w) == sum(gamma_length(v) for v in values)
		r = BitReader(w.bits())
		assert [gamma_decode(r) for _ in values] == values
		assert r.at_end()

	def test_length_formula(self):
		for n in range(1, 200):
			assert gamma_length(n) == 2 * math.floor(math.log2(n)) + 1

	def test_rejects_zero(self):
		with pytest.raises(CodeError):
			gamma_encode(BitWriter(), 0)


class TestUniform:
	def test_thesis_example(self):
		# Ch 3: U on {0..4} uses 3 bits; 4 -> 100.
		assert [bits_of(uniform_encode, v, 5) for v in range(5)] == [
			"000",
			"001",
			"010",
			"011",
			"100",
		]

	def test_singleton_alphabet_costs_nothing(self):
		assert bits_of(uniform_encode, 0, 1) == ""
		assert uniform_length(1) == 0 and uniform_length(1, theoretical=True) == 0

	def test_theoretical(self):
		assert uniform_length(5, theoretical=True) == pytest.approx(math.log2(5))

	@given(st.integers(1, 10**6), st.data())
	def test_round_trip(self, n, data):
		v = data.draw(st.integers(0, n - 1))
		w = BitWriter()
		uniform_encode(w, v, n)
		assert len(w) == uniform_length(n)
		assert uniform_decode(BitReader(w.bits()), n) == v

	def test_out_of_range(self):
		with pytest.raises(CodeError):
			uniform_encode(BitWriter(), 5, 5)
		with pytest.raises(DecodeError):
			uniform_decode(BitReader("111"), 5)


class TestQuasiUniform:
	def test_thesis_example(self):
		# Ch 3 shortlex example: aac is the 14th string -> 00101 1101.
		assert bits_of(quasi_uniform_encode, 14) == "001011101"

	@given(st.integers(1, 10**12))
	def test_round_trip(self, n):
		w = BitWriter()
		quasi_uniform_encode(w, n)
		assert len(w) == quasi_uniform_length(n)
		assert quasi_uniform_decode(BitReader(w.bits())) == n

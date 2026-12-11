"""Tests for src/itgm/codes/subsets.py."""

import math
from itertools import combinations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.subsets import (
	binomial,
	ceil_lg_binomial,
	lg_binomial,
	quasi_uniform_subset_decode,
	quasi_uniform_subset_encode,
	quasi_uniform_subset_length,
	rank_subset,
	subset_decode,
	subset_encode,
	subset_length,
	unrank_subset,
)
from itgm.errors import CodeError, DecodeError


def test_binomial():
	assert binomial(12, 4) == 495 and binomial(3, 5) == 0


@pytest.mark.parametrize("n", range(9))
def test_rank_matches_combinations_order(n):
	for k in range(n + 1):
		for r, c in enumerate(combinations(range(n), k)):
			assert rank_subset(c, n) == r
			assert unrank_subset(r, n, k) == c


def test_thesis_rank_91():
	# Ch 3: {2,3,5,7} among the 4-subsets of {1..10} has rank 91 -> 01011011.
	assert rank_subset([1, 2, 4, 6], 10) == 91
	w = BitWriter()
	subset_encode(w, [1, 2, 4, 6], 10)
	assert str(w.bits()) == "01011011"


@given(st.integers(0, 300), st.data())
def test_rank_round_trip_large(n, data):
	subset = data.draw(st.frozensets(st.integers(0, max(n - 1, 0)), max_size=n))
	subset = {x for x in subset if x < n}
	r = rank_subset(subset, n)
	assert 0 <= r < math.comb(n, len(subset))
	assert unrank_subset(r, n, len(subset)) == tuple(sorted(subset))


def test_rank_errors():
	with pytest.raises(CodeError):
		rank_subset([3], 3)
	with pytest.raises(CodeError):
		unrank_subset(10, 5, 2)
	with pytest.raises(CodeError):
		unrank_subset(0, 2, 3)


def test_ceil_lg_binomial_small_exact():
	for n in range(0, 60):
		for k in range(n + 1):
			assert ceil_lg_binomial(n, k) == (math.comb(n, k) - 1).bit_length()


@pytest.mark.parametrize(
	("n", "k"),
	[(2048, 1), (4096, 1), (1025, 1), (2000, 2), (5000, 3), (3000, 1500)],
)
def test_ceil_lg_binomial_large_exact(n, k):
	# Includes exact powers of two (C(2048, 1), C(4096, 1)) and their neighbours.
	assert ceil_lg_binomial(n, k) == (math.comb(n, k) - 1).bit_length()


@pytest.mark.slow
def test_ceil_lg_binomial_many_large():
	for n in range(1025, 1400):
		for k in (1, 2, 3, n // 3, n // 2):
			assert ceil_lg_binomial(n, k) == (math.comb(n, k) - 1).bit_length()


def test_lg_binomial():
	assert lg_binomial(12, 4) == pytest.approx(math.log2(495))
	assert lg_binomial(5000, 7) == pytest.approx(math.log2(math.comb(5000, 7)))
	assert lg_binomial(10, 0) == 0


@given(st.integers(1, 40), st.data())
def test_subset_code_round_trip(n, data):
	subset = data.draw(st.frozensets(st.integers(0, n - 1)))
	w = BitWriter()
	subset_encode(w, subset, n)
	assert len(w) == subset_length(n, len(subset))
	assert subset_length(n, len(subset), theoretical=True) <= len(w)
	assert subset_decode(BitReader(w.bits()), n, len(subset)) == tuple(sorted(subset))


def test_subset_decode_rank_out_of_range():
	# C(5, 2) = 10 needs 4 bits; 1111 = 15 is not a rank.
	with pytest.raises(DecodeError):
		subset_decode(BitReader("1111"), 5, 2)


class TestQuasiUniformSubset:
	def test_corrected_thesis_example(self):
		# Errata 3.4: {2,3,5,7} -> gamma(4) gamma(4) and rank 59 of C(8, 4) in 7 bits.
		w = BitWriter()
		quasi_uniform_subset_encode(w, [2, 3, 5, 7])
		assert str(w.bits()) == "00100" + "00100" + "0111011"

	@given(st.frozensets(st.integers(0, 200), min_size=1))
	def test_round_trip(self, subset):
		w = BitWriter()
		quasi_uniform_subset_encode(w, subset)
		assert len(w) == quasi_uniform_subset_length(subset)
		r = BitReader(w.bits())
		assert quasi_uniform_subset_decode(r) == tuple(sorted(subset))

	def test_rejects_empty(self):
		with pytest.raises(CodeError):
			quasi_uniform_subset_encode(BitWriter(), [])

"""Tests for src/itgm/codes/matrix.py."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.integers import EliasGamma
from itgm.codes.matrix import (
	COUNT_CODES,
	K,
	KMinusNPlus1,
	KPlus1,
	matrix_decode,
	matrix_encode,
	matrix_length,
	positions_of,
	sized_matrix_decode,
	sized_matrix_encode,
	sized_matrix_length,
)
from itgm.codes.subsets import rank_subset
from itgm.errors import CodeError, DecodeError

# The thesis sends integers in Elias gamma.
GAMMA = EliasGamma()

# The matrix of the thesis's Ch 3 Gamma example.
A = [[0, 1, 0], [1, 0, 0], [0, 0, 1], [0, 1, 0]]


def test_thesis_gamma_example():
	m, n, pos = positions_of(A)
	assert (m, n) == (4, 3) and rank_subset(pos, 12) == 224
	w = BitWriter()
	sized_matrix_encode(w, pos, m, n, KPlus1(), GAMMA)
	# gamma(4) gamma(3) gamma(4+1) then rank 224 in 9 bits.
	assert str(w.bits()) == "00100" + "011" + "00101" + "011100000"
	assert sized_matrix_decode(BitReader(w.bits()), KPlus1(), GAMMA) == (
		m,
		n,
		pos,
	)


def test_corrected_thesis_gamma_example():
	# Errata 3.5: k is sent as gamma(k - n + 1) = gamma(2), which needs a 1 in
	# every column, as this matrix and every incidence matrix have.
	m, n, pos = positions_of(A)
	w = BitWriter()
	sized_matrix_encode(w, pos, m, n, KMinusNPlus1(), GAMMA)
	assert str(w.bits()) == "00100" + "011" + "010" + "011100000"


@pytest.mark.parametrize(
	("code", "value"),
	[(K(), 4), (KPlus1(), 5), (KMinusNPlus1(), 2)],
)
def test_count_values(code, value):
	assert code.value(4, 4, 3) == value
	assert code.count(value, 4, 3) == 4


def test_count_code_domains():
	with pytest.raises(CodeError):
		K().value(0, 2, 2)
	with pytest.raises(CodeError):
		KMinusNPlus1().value(2, 4, 3)
	assert KPlus1().value(0, 2, 2) == 1


def test_count_codes_are_equal_by_type():
	assert K() == K() and K() != KPlus1()


def test_zero_columns_emits_nothing():
	for code in COUNT_CODES:
		w = BitWriter()
		matrix_encode(w, [], 4, 0, code)
		assert len(w) == 0 and matrix_length(4, 0, 0, code) == 0
		assert matrix_decode(BitReader(""), 4, 0, code) == ()
	with pytest.raises(CodeError):
		matrix_encode(BitWriter(), [0], 4, 0, K())


@st.composite
def matrices(draw):
	m = draw(st.integers(1, 6))
	n = draw(st.integers(1, 6))
	cols = []
	for _ in range(n):
		cols.append(draw(st.frozensets(st.integers(0, m - 1), min_size=1)))
	pos = sorted(r * n + c for c, rows in enumerate(cols) for r in rows)
	return m, n, pos


@pytest.mark.parametrize("code", COUNT_CODES, ids=lambda c: c.name)
@given(st.lists(matrices(), min_size=1, max_size=4))
def test_round_trip_and_length(code, mats):
	w = BitWriter()
	for m, n, pos in mats:
		before = len(w)
		matrix_encode(w, pos, m, n, code)
		assert len(w) - before == matrix_length(m, n, len(pos), code)
		assert matrix_length(m, n, len(pos), code, theoretical=True) <= len(w) - before
	r = BitReader(w.bits())
	for m, n, pos in mats:
		assert matrix_decode(r, m, n, code) == tuple(pos)
	assert r.at_end()


def test_sized_length():
	m, n, pos = positions_of(A)
	assert sized_matrix_length(m, n, len(pos), KPlus1(), integer_code=GAMMA) == 22


def test_decode_errors():
	# k = 13 ones cannot fit a 4 x 3 matrix.
	w = BitWriter()
	K().encode(w, 13, 4, 3, GAMMA)
	with pytest.raises(DecodeError):
		matrix_decode(BitReader(w.bits()), 4, 3, K(), GAMMA)
	# k = 1 in a 2 x 1 matrix: C(2, 1) = 2, rank needs 1 bit; fine. Use a rank
	# out of range instead: k = 1 in a 3 x 1 matrix, 2 bits, rank 3.
	w = BitWriter()
	K().encode(w, 1, 3, 1, GAMMA)
	w.write(3, 2)
	with pytest.raises(DecodeError):
		matrix_decode(BitReader(w.bits()), 3, 1, K(), GAMMA)


def test_positions_of_rejects_ragged():
	with pytest.raises(CodeError):
		positions_of([[0, 1], [1]])

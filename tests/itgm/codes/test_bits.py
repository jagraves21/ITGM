"""Tests for src/itgm/codes/bits.py."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.errors import CodeError, DecodeError

bit_strings = st.text(alphabet="01", max_size=40)


class TestBits:
	def test_str_len_eq(self):
		b = Bits("0101")
		assert str(b) == "0101" and len(b) == 4
		assert b == Bits.from_str("01 01") == Bits.from_str("01_01")
		assert hash(b) == hash(Bits("0101"))
		assert Bits("01") + Bits("1") == Bits("011")

	def test_rejects_other_characters(self):
		with pytest.raises(CodeError):
			Bits("012")

	def test_from_int(self):
		assert str(Bits.from_int(5, 4)) == "0101"
		assert str(Bits.from_int(0, 0)) == ""
		with pytest.raises(CodeError):
			Bits.from_int(4, 2)

	@given(bit_strings)
	def test_bytes_round_trip(self, text):
		b = Bits(text)
		data = b.to_bytes()
		assert len(data) == (len(text) + 7) // 8
		assert Bits.from_bytes(data, len(text)) == b

	def test_to_int(self):
		assert Bits("").to_int() == 0
		assert Bits("1010").to_int() == 10


class TestWriterReader:
	@given(st.lists(st.tuples(st.integers(0, 64), st.integers(0, 2**64)), max_size=10))
	def test_round_trip(self, items):
		items = [(w, v % (1 << w)) for w, v in items]
		w = BitWriter()
		for width, value in items:
			w.write(value, width)
		assert len(w) == sum(width for width, _ in items)
		r = BitReader(w.bits())
		assert [r.read(width) for width, _ in items] == [v for _, v in items]
		assert r.at_end()

	def test_write_rejects_bad_values(self):
		w = BitWriter()
		for value, width in [(4, 2), (-1, 3), (1, -1), (True, 1)]:
			with pytest.raises(CodeError):
				w.write(value, width)
		with pytest.raises(CodeError):
			w.write_bit(2)

	def test_write_bit_and_bits(self):
		w = BitWriter()
		w.write_bit(1)
		w.write_bits(Bits("00"))
		w.write_bit(0)
		assert w.bits() == Bits("1000")

	def test_read_past_end(self):
		r = BitReader("101")
		assert r.read(2) == 2 and r.position == 2 and r.remaining() == 1
		with pytest.raises(DecodeError):
			r.read(2)

	def test_count_zeros(self):
		r = BitReader("0001")
		assert r.count_zeros() == 3 and r.at_end()
		with pytest.raises(DecodeError):
			BitReader("000").count_zeros()

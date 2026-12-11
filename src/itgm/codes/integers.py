"""Codes for integers: Elias gamma, the fixed-length code U_n, and the
quasi-uniform integer code of the thesis's Chapter 3.

Every code has an ``*_encode(writer, ...)``, a ``*_decode(reader, ...)`` and a
``*_length(...)`` function. Theoretical lengths replace a uniform code's
``ceil(lg n)`` with ``lg n``; Elias gamma lengths are always integers.
"""

from __future__ import annotations

import math

from itgm.codes.bits import BitReader, BitWriter
from itgm.errors import CodeError, DecodeError


def _check_int(name: str, value: object, minimum: int) -> None:
	if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
		raise CodeError(f"{name} must be an int >= {minimum}, got {value!r}")


def ceil_lg(n: int) -> int:
	"""``ceil(lg n)`` for an int ``n >= 1``, computed exactly."""
	_check_int("n", n, 1)
	return (n - 1).bit_length()


# -- Elias gamma ------------------------------------------------------------------


def gamma_length(n: int) -> int:
	"""Length of the Elias gamma codeword of ``n >= 1``: ``2 floor(lg n) + 1``."""
	_check_int("gamma argument", n, 1)
	return 2 * n.bit_length() - 1


def gamma_encode(writer: BitWriter, n: int) -> None:
	"""Write ``floor(lg n)`` zeros, then ``n`` in binary (``n >= 1``)."""
	_check_int("gamma argument", n, 1)
	b = n.bit_length()
	writer.write(0, b - 1)
	writer.write(n, b)


def gamma_decode(reader: BitReader) -> int:
	"""Read one Elias gamma codeword."""
	zeros = reader.count_zeros()
	return (1 << zeros) | reader.read(zeros)


# -- fixed-length code U_n --------------------------------------------------------


def uniform_length(n: int, theoretical: bool = False) -> int | float:
	"""Length of U_n, the fixed-length code on ``0 .. n-1`` (0 bits when n = 1)."""
	_check_int("alphabet size", n, 1)
	return math.log2(n) if theoretical else ceil_lg(n)


def uniform_encode(writer: BitWriter, value: int, n: int) -> None:
	"""Write ``value`` in ``ceil(lg n)`` bits."""
	_check_int("alphabet size", n, 1)
	if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < n:
		raise CodeError(f"value {value!r} is not in 0 .. {n - 1}")
	writer.write(value, ceil_lg(n))


def uniform_decode(reader: BitReader, n: int) -> int:
	"""Read a value written by :func:`uniform_encode`."""
	_check_int("alphabet size", n, 1)
	value = reader.read(ceil_lg(n))
	if value >= n:
		raise DecodeError(f"value {value} is not in 0 .. {n - 1}")
	return value


# -- quasi-uniform integer code (Chapter 3) ---------------------------------------


def quasi_uniform_length(n: int) -> int:
	"""Length of the quasi-uniform codeword of ``n >= 1``."""
	_check_int("value", n, 1)
	m = ceil_lg(n)
	return gamma_length(m + 1) + m


def quasi_uniform_encode(writer: BitWriter, n: int) -> None:
	"""Write ``gamma(m + 1)`` with ``m = ceil(lg n)``, then ``n - 1`` in ``m`` bits.

	This is the code of the thesis's Chapter 3 shortlex example, where the
	string ``aac`` is the 14th string and is sent as ``00101 1101``.
	"""
	_check_int("value", n, 1)
	m = ceil_lg(n)
	gamma_encode(writer, m + 1)
	writer.write(n - 1, m)


def quasi_uniform_decode(reader: BitReader) -> int:
	"""Read a value written by :func:`quasi_uniform_encode`."""
	m = gamma_decode(reader) - 1
	return reader.read(m) + 1

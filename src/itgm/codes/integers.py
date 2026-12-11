"""Codes for integers: Elias gamma, delta and omega, the fixed-length code U_n,
and the quasi-uniform integer code of the thesis's Chapter 3.

Every code has an ``*_encode(writer, ...)``, a ``*_decode(reader, ...)`` and a
``*_length(...)`` function. Theoretical lengths replace a uniform code's
``ceil(lg n)`` with ``lg n``; Elias code lengths are always integers.

The graph codes send their integers with a configurable :class:`IntegerCode`:
:class:`EliasGamma`, :class:`EliasDelta` (the default) or :class:`EliasOmega`.
All three send 1 as the single bit ``1`` (gamma, delta) or ``0`` (omega), so
the view offsets between graph types are the same under each.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar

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


# -- Elias delta ------------------------------------------------------------------


def delta_length(n: int) -> int:
	"""Length of the Elias delta codeword of ``n >= 1``.

	``floor(lg n) + 2 floor(lg(floor(lg n) + 1)) + 1``.
	"""
	_check_int("delta argument", n, 1)
	b = n.bit_length()
	return gamma_length(b) + b - 1


def delta_encode(writer: BitWriter, n: int) -> None:
	"""Write ``gamma(floor(lg n) + 1)``, then ``n`` in binary without its leading 1."""
	_check_int("delta argument", n, 1)
	b = n.bit_length()
	gamma_encode(writer, b)
	writer.write(n - (1 << (b - 1)), b - 1)


def delta_decode(reader: BitReader) -> int:
	"""Read one Elias delta codeword."""
	b = gamma_decode(reader)
	return (1 << (b - 1)) | reader.read(b - 1)


# -- Elias omega ------------------------------------------------------------------


def _omega_groups(n: int) -> list[int]:
	"""The values written by omega, outermost first (each in binary)."""
	groups = []
	while n > 1:
		groups.append(n)
		n = n.bit_length() - 1
	groups.reverse()
	return groups


def omega_length(n: int) -> int:
	"""Length of the Elias omega codeword of ``n >= 1``."""
	_check_int("omega argument", n, 1)
	return sum(v.bit_length() for v in _omega_groups(n)) + 1


def omega_encode(writer: BitWriter, n: int) -> None:
	"""Write ``n`` in binary, preceded by its length - 1 written the same way.

	The recursion stops at 1, and a final ``0`` ends the codeword.
	"""
	_check_int("omega argument", n, 1)
	for v in _omega_groups(n):
		writer.write(v, v.bit_length())
	writer.write_bit(0)


def omega_decode(reader: BitReader) -> int:
	"""Read one Elias omega codeword."""
	n = 1
	while reader.read_bit():
		n = (1 << n) | reader.read(n)
	return n


# -- integer codes for the graph codes ---------------------------------------------


class IntegerCode:
	"""A prefix-free code for the integers ``n >= 1``."""

	name: ClassVar[str]

	def encode(self, writer: BitWriter, n: int) -> None:
		raise NotImplementedError

	def decode(self, reader: BitReader) -> int:
		raise NotImplementedError

	def length(self, n: int) -> int:
		raise NotImplementedError


@dataclass(frozen=True)
class EliasGamma(IntegerCode):
	"""Elias gamma, ``2 floor(lg n) + 1`` bits; the code the thesis uses."""

	name: ClassVar[str] = "gamma"

	def encode(self, writer: BitWriter, n: int) -> None:
		gamma_encode(writer, n)

	def decode(self, reader: BitReader) -> int:
		return gamma_decode(reader)

	def length(self, n: int) -> int:
		return gamma_length(n)


@dataclass(frozen=True)
class EliasDelta(IntegerCode):
	"""Elias delta, about ``lg n + 2 lg lg n`` bits; the default.

	It is at most one bit longer than gamma (for n = 2, 3 and 8 .. 15), the same
	for n = 1, 4 .. 7 and 16 .. 31, and shorter from 32 on.
	"""

	name: ClassVar[str] = "delta"

	def encode(self, writer: BitWriter, n: int) -> None:
		delta_encode(writer, n)

	def decode(self, reader: BitReader) -> int:
		return delta_decode(reader)

	def length(self, n: int) -> int:
		return delta_length(n)


@dataclass(frozen=True)
class EliasOmega(IntegerCode):
	"""Elias omega, about ``lg n + lg lg n + ...`` bits."""

	name: ClassVar[str] = "omega"

	def encode(self, writer: BitWriter, n: int) -> None:
		omega_encode(writer, n)

	def decode(self, reader: BitReader) -> int:
		return omega_decode(reader)

	def length(self, n: int) -> int:
		return omega_length(n)


#: All integer codes, for tests and tools.
INTEGER_CODES: tuple[IntegerCode, ...] = (EliasDelta(), EliasGamma(), EliasOmega())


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

"""The sparse (0,1)-matrix code Gamma and its pluggable count codes.

A matrix is given by its size ``m x n`` and the set of positions of its 1s,
numbered row by row (the 1 in row ``r`` and column ``c`` is position
``r * n + c``). ``Gamma_{m,n}`` sends the number of 1s, ``k``, as a positive integer
chosen by a *count code* and written with an *integer code*, then the
lexicographic rank of the set of positions among all ``C(mn, k)`` such sets (see
:mod:`itgm.codes.subsets`). When ``n = 0`` it sends nothing.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import ClassVar

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.integers import EliasDelta, IntegerCode
from itgm.codes.subsets import (
	_sorted_subset,
	ceil_lg_binomial,
	lg_binomial,
	rank_subset,
	unrank_subset,
)
from itgm.errors import CodeError, DecodeError

# -- count codes ------------------------------------------------------------------


class CountCode:
	"""Maps ``k``, the number of 1s in an ``m x n`` matrix, to a positive integer.

	The integer is then sent with the configured :class:`IntegerCode`.
	"""

	name: ClassVar[str]

	def value(self, k: int, m: int, n: int) -> int:
		"""The positive integer that is sent for ``k``."""
		raise NotImplementedError

	def count(self, value: int, m: int, n: int) -> int:
		"""The inverse of :meth:`value`."""
		raise NotImplementedError

	def encode(
		self, writer: BitWriter, k: int, m: int, n: int, integer_code: IntegerCode
	) -> None:
		integer_code.encode(writer, self.value(k, m, n))

	def decode(
		self, reader: BitReader, m: int, n: int, integer_code: IntegerCode
	) -> int:
		k = self.count(integer_code.decode(reader), m, n)
		if k > m * n:
			raise DecodeError(f"{k} ones do not fit in a {m} x {n} matrix")
		return k

	def length(self, k: int, m: int, n: int, integer_code: IntegerCode) -> int:
		return integer_code.length(self.value(k, m, n))


@dataclass(frozen=True)
class K(CountCode):
	"""Sends ``k``; needs ``k >= 1``. Used by most Chapter 6 examples."""

	name: ClassVar[str] = "k"

	def value(self, k: int, m: int, n: int) -> int:
		if k < 1:
			raise CodeError("count code K cannot send k = 0")
		return k

	def count(self, value: int, m: int, n: int) -> int:
		return value


@dataclass(frozen=True)
class KPlus1(CountCode):
	"""Sends ``k + 1``, so any ``k >= 0``; the Chapter 3 example."""

	name: ClassVar[str] = "k+1"

	def value(self, k: int, m: int, n: int) -> int:
		if k < 0:
			raise CodeError(f"k must be >= 0, got {k}")
		return k + 1

	def count(self, value: int, m: int, n: int) -> int:
		return value - 1


@dataclass(frozen=True)
class KMinusNPlus1(CountCode):
	"""Sends ``k - n + 1``; needs a 1 in every column (``k >= n``).

	This is the default: incidence matrices always have a 1 in every column.
	"""

	name: ClassVar[str] = "k-n+1"

	def value(self, k: int, m: int, n: int) -> int:
		if k < n:
			raise CodeError(
				f"count code KMinusNPlus1 needs k >= n, got k = {k}, n = {n}"
			)
		return k - n + 1

	def count(self, value: int, m: int, n: int) -> int:
		return value + n - 1


#: All count codes, for tests and tools.
COUNT_CODES: tuple[CountCode, ...] = (KMinusNPlus1(), K(), KPlus1())

#: The integer code used when none is given.
DEFAULT_INTEGER_CODE: IntegerCode = EliasDelta()


# -- Gamma_{m,n} ------------------------------------------------------------------


def _check_dims(m: int, n: int) -> None:
	for name, v in (("m", m), ("n", n)):
		if isinstance(v, bool) or not isinstance(v, int) or v < 0:
			raise CodeError(f"matrix dimension {name} must be an int >= 0, got {v!r}")


def matrix_length(
	m: int,
	n: int,
	k: int,
	count_code: CountCode,
	theoretical: bool = False,
	integer_code: IntegerCode = DEFAULT_INTEGER_CODE,
) -> int | float:
	"""Length of ``Gamma_{m,n}`` for a matrix with ``k`` ones (depends only on k)."""
	_check_dims(m, n)
	if n == 0 or m == 0:
		return 0
	if not 0 <= k <= m * n:
		raise CodeError(f"{k} ones do not fit in a {m} x {n} matrix")
	rank = lg_binomial(m * n, k) if theoretical else ceil_lg_binomial(m * n, k)
	return count_code.length(k, m, n, integer_code) + rank


def matrix_encode(
	writer: BitWriter,
	positions: Iterable[int],
	m: int,
	n: int,
	count_code: CountCode,
	integer_code: IntegerCode = DEFAULT_INTEGER_CODE,
) -> None:
	"""Write ``Gamma_{m,n}`` of the matrix whose 1s are at ``positions``."""
	_check_dims(m, n)
	if n == 0 or m == 0:
		items = sorted(positions)
		if items:
			raise CodeError(f"a {m} x {n} matrix has no positions")
		return
	items = _sorted_subset(positions, m * n)
	k = len(items)
	count_code.encode(writer, k, m, n, integer_code)
	writer.write(rank_subset(items, m * n), ceil_lg_binomial(m * n, k))


def matrix_decode(
	reader: BitReader,
	m: int,
	n: int,
	count_code: CountCode,
	integer_code: IntegerCode = DEFAULT_INTEGER_CODE,
) -> tuple[int, ...]:
	"""Read ``Gamma_{m,n}``; return the sorted positions of the 1s."""
	_check_dims(m, n)
	if n == 0 or m == 0:
		return ()
	k = count_code.decode(reader, m, n, integer_code)
	if k < 0:
		raise DecodeError(f"decoded a negative number of ones ({k})")
	total = math.comb(m * n, k)
	rank = reader.read(ceil_lg_binomial(m * n, k))
	if rank >= total:
		raise DecodeError(f"matrix rank {rank} is not below C({m * n}, {k})")
	return unrank_subset(rank, m * n, k)


def sized_matrix_length(
	m: int,
	n: int,
	k: int,
	count_code: CountCode,
	theoretical: bool = False,
	integer_code: IntegerCode = DEFAULT_INTEGER_CODE,
) -> int | float:
	"""Length of ``Gamma`` with dimensions: ``m``, ``n``, then ``Gamma_{m,n}``."""
	return (
		integer_code.length(m)
		+ integer_code.length(n)
		+ matrix_length(m, n, k, count_code, theoretical, integer_code)
	)


def sized_matrix_encode(
	writer: BitWriter,
	positions: Iterable[int],
	m: int,
	n: int,
	count_code: CountCode,
	integer_code: IntegerCode = DEFAULT_INTEGER_CODE,
) -> None:
	"""Write ``m``, ``n``, then ``Gamma_{m,n}`` (Chapter 3); needs ``m, n >= 1``."""
	integer_code.encode(writer, m)
	integer_code.encode(writer, n)
	matrix_encode(writer, positions, m, n, count_code, integer_code)


def sized_matrix_decode(
	reader: BitReader,
	count_code: CountCode,
	integer_code: IntegerCode = DEFAULT_INTEGER_CODE,
) -> tuple[int, int, tuple[int, ...]]:
	"""Read ``Gamma`` with dimensions; return ``(m, n, positions)``."""
	m = integer_code.decode(reader)
	n = integer_code.decode(reader)
	return m, n, matrix_decode(reader, m, n, count_code, integer_code)


def positions_of(rows: Iterable[Iterable[int]]) -> tuple[int, int, tuple[int, ...]]:
	"""``(m, n, positions)`` of a matrix given as rows of 0s and 1s."""
	rows = [list(r) for r in rows]
	m = len(rows)
	n = len(rows[0]) if rows else 0
	if any(len(r) != n for r in rows):
		raise CodeError("matrix rows must all have the same length")
	positions = tuple(
		i * n + j for i, r in enumerate(rows) for j, x in enumerate(r) if x
	)
	return m, n, positions

"""The sparse (0,1)-matrix code Gamma and its pluggable count codes.

A matrix is given by its size ``m x n`` and the set of positions of its 1s,
numbered row by row (the 1 in row ``r`` and column ``c`` is position
``r * n + c``). ``Gamma_{m,n}`` sends the number of 1s, ``k``, with a *count
code*, then the lexicographic rank of the set of positions among all
``C(mn, k)`` such sets (see :mod:`itgm.codes.subsets`). When ``n = 0`` it sends
nothing.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import ClassVar

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.integers import gamma_decode, gamma_encode, gamma_length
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
	"""Encodes ``k``, the number of 1s in an ``m x n`` matrix, given ``m`` and ``n``."""

	name: ClassVar[str]

	def value(self, k: int, m: int, n: int) -> int:
		"""The positive integer that is sent with Elias gamma."""
		raise NotImplementedError

	def count(self, value: int, m: int, n: int) -> int:
		"""The inverse of :meth:`value`."""
		raise NotImplementedError

	def encode(self, writer: BitWriter, k: int, m: int, n: int) -> None:
		gamma_encode(writer, self.value(k, m, n))

	def decode(self, reader: BitReader, m: int, n: int) -> int:
		k = self.count(gamma_decode(reader), m, n)
		if k > m * n:
			raise DecodeError(f"{k} ones do not fit in a {m} x {n} matrix")
		return k

	def length(self, k: int, m: int, n: int) -> int:
		return gamma_length(self.value(k, m, n))


@dataclass(frozen=True)
class GammaK(CountCode):
	"""Sends ``gamma(k)``; needs ``k >= 1``. Used by most Chapter 6 examples."""

	name: ClassVar[str] = "gamma(k)"

	def value(self, k: int, m: int, n: int) -> int:
		if k < 1:
			raise CodeError("GammaK cannot send k = 0")
		return k

	def count(self, value: int, m: int, n: int) -> int:
		return value


@dataclass(frozen=True)
class GammaKPlus1(CountCode):
	"""Sends ``gamma(k + 1)``, so any ``k >= 0``; the Chapter 3 definition."""

	name: ClassVar[str] = "gamma(k+1)"

	def value(self, k: int, m: int, n: int) -> int:
		if k < 0:
			raise CodeError(f"k must be >= 0, got {k}")
		return k + 1

	def count(self, value: int, m: int, n: int) -> int:
		return value - 1


@dataclass(frozen=True)
class GammaKMinusNPlus1(CountCode):
	"""Sends ``gamma(k - n + 1)``; needs a 1 in every column (``k >= n``).

	This is the default: incidence matrices always have a 1 in every column.
	"""

	name: ClassVar[str] = "gamma(k-n+1)"

	def value(self, k: int, m: int, n: int) -> int:
		if k < n:
			raise CodeError(f"GammaKMinusNPlus1 needs k >= n, got k = {k}, n = {n}")
		return k - n + 1

	def count(self, value: int, m: int, n: int) -> int:
		return value + n - 1


#: All count codes, for tests and tools.
COUNT_CODES: tuple[CountCode, ...] = (GammaKMinusNPlus1(), GammaK(), GammaKPlus1())


# -- Gamma_{m,n} ------------------------------------------------------------------


def _check_dims(m: int, n: int) -> None:
	for name, v in (("m", m), ("n", n)):
		if isinstance(v, bool) or not isinstance(v, int) or v < 0:
			raise CodeError(f"matrix dimension {name} must be an int >= 0, got {v!r}")


def matrix_length(
	m: int, n: int, k: int, count_code: CountCode, theoretical: bool = False
) -> int | float:
	"""Length of ``Gamma_{m,n}`` for a matrix with ``k`` ones (depends only on k)."""
	_check_dims(m, n)
	if n == 0 or m == 0:
		return 0
	if not 0 <= k <= m * n:
		raise CodeError(f"{k} ones do not fit in a {m} x {n} matrix")
	rank = lg_binomial(m * n, k) if theoretical else ceil_lg_binomial(m * n, k)
	return count_code.length(k, m, n) + rank


def matrix_encode(
	writer: BitWriter,
	positions: Iterable[int],
	m: int,
	n: int,
	count_code: CountCode,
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
	count_code.encode(writer, k, m, n)
	writer.write(rank_subset(items, m * n), ceil_lg_binomial(m * n, k))


def matrix_decode(
	reader: BitReader, m: int, n: int, count_code: CountCode
) -> tuple[int, ...]:
	"""Read ``Gamma_{m,n}``; return the sorted positions of the 1s."""
	_check_dims(m, n)
	if n == 0 or m == 0:
		return ()
	k = count_code.decode(reader, m, n)
	if k < 0:
		raise DecodeError(f"decoded a negative number of ones ({k})")
	total = math.comb(m * n, k)
	rank = reader.read(ceil_lg_binomial(m * n, k))
	if rank >= total:
		raise DecodeError(f"matrix rank {rank} is not below C({m * n}, {k})")
	return unrank_subset(rank, m * n, k)


def sized_matrix_length(
	m: int, n: int, k: int, count_code: CountCode, theoretical: bool = False
) -> int | float:
	"""Length of ``Gamma`` with dimensions: ``gamma(m) gamma(n) Gamma_{m,n}``."""
	return (
		gamma_length(m)
		+ gamma_length(n)
		+ matrix_length(m, n, k, count_code, theoretical)
	)


def sized_matrix_encode(
	writer: BitWriter, positions: Iterable[int], m: int, n: int, count_code: CountCode
) -> None:
	"""Write ``gamma(m) gamma(n) Gamma_{m,n}`` (Chapter 3); needs ``m, n >= 1``."""
	gamma_encode(writer, m)
	gamma_encode(writer, n)
	matrix_encode(writer, positions, m, n, count_code)


def sized_matrix_decode(
	reader: BitReader, count_code: CountCode
) -> tuple[int, int, tuple[int, ...]]:
	"""Read ``Gamma`` with dimensions; return ``(m, n, positions)``."""
	m = gamma_decode(reader)
	n = gamma_decode(reader)
	return m, n, matrix_decode(reader, m, n, count_code)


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

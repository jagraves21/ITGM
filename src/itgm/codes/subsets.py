"""Binomials, k-subset ranking, and codes for subsets.

Subsets of ``0 .. n-1`` are ranked in lexicographic order of their sorted
elements, as in the thesis's Chapter 3 (``{2, 3, 5, 7}`` among the 4-subsets
of ``1 .. 10`` has rank 91). In terms of indicator bit strings this order puts
1 before 0, so ``{0, .., k-1}`` has rank 0.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from itgm import _backend
from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.integers import _check_int, ceil_lg, gamma_decode, gamma_encode
from itgm.codes.integers import gamma_length as _gamma_length
from itgm.errors import CodeError, DecodeError

#: Below this many elements, lengths are computed from exact binomials.
_EXACT_LIMIT = 1024
#: Relative distance from an integer below which a float lg is recomputed exactly.
_TOLERANCE = 1e-9
_LN2 = math.log(2.0)


def _check_nk(n: int, k: int) -> None:
	_check_int("n", n, 0)
	_check_int("k", k, 0)
	if k > n:
		raise CodeError(f"cannot choose {k} of {n}")


def binomial(n: int, k: int) -> int:
	"""The exact binomial coefficient ``C(n, k)`` (0 when ``k > n``)."""
	_check_int("n", n, 0)
	_check_int("k", k, 0)
	return math.comb(n, k)


def _lg_binomial_float(n: int, k: int) -> float:
	if n <= _EXACT_LIMIT:
		return math.log2(math.comb(n, k))
	value = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
	return max(0.0, value / _LN2)


def lg_binomial(n: int, k: int) -> float:
	"""``lg C(n, k)`` as a float, for ``0 <= k <= n``."""
	_check_nk(n, k)
	return _lg_binomial_float(n, k)


def ceil_lg_binomial(n: int, k: int) -> int:
	"""``ceil(lg C(n, k))``, exact, for ``0 <= k <= n``.

	Small cases use the exact binomial. Large cases use a float and fall back to
	the exact binomial only when the float is too close to an integer to round
	safely, so big integers are rarely built.
	"""
	_check_nk(n, k)
	k = min(k, n - k)
	if k == 0:
		return 0
	if n <= _EXACT_LIMIT:
		return ceil_lg(math.comb(n, k))
	value = _lg_binomial_float(n, k)
	nearest = round(value)
	if abs(value - nearest) <= _TOLERANCE * max(1.0, value):
		return ceil_lg(math.comb(n, k))
	return math.ceil(value)


# -- ranking ----------------------------------------------------------------------


def _sorted_subset(subset: Iterable[int], n: int) -> list[int]:
	items = sorted(subset)
	for x in items:
		if isinstance(x, bool) or not isinstance(x, int) or not 0 <= x < n:
			raise CodeError(f"subset element {x!r} is not in 0 .. {n - 1}")
	if any(a == b for a, b in zip(items, items[1:], strict=False)):
		raise CodeError("subset elements must be distinct")
	return items


def rank_subset(subset: Iterable[int], n: int) -> int:
	"""The lexicographic rank of a subset of ``0 .. n-1`` among subsets of its size.

	Uses ``lex rank = C(n, k) - 1 - colex rank of {n-1-x}``.
	"""
	_check_int("n", n, 0)
	items = _sorted_subset(subset, n)
	return _backend.active().rank_subset(items, n)


def _rank_subset(items: list[int], n: int) -> int:
	"""The pure-Python :func:`rank_subset`, for a sorted, checked subset."""
	k = len(items)
	colex = 0
	for i, x in enumerate(reversed(items), start=1):
		colex += math.comb(n - 1 - x, i)
	return math.comb(n, k) - 1 - colex


def unrank_subset(rank: int, n: int, k: int) -> tuple[int, ...]:
	"""The ``k``-subset of ``0 .. n-1`` with lexicographic rank ``rank``, sorted."""
	_check_nk(n, k)
	total = math.comb(n, k)
	if isinstance(rank, bool) or not isinstance(rank, int) or not 0 <= rank < total:
		raise CodeError(f"rank {rank!r} is not in 0 .. {total - 1}")
	return _backend.active().unrank_subset(rank, n, k)


def _unrank_subset(rank: int, n: int, k: int) -> tuple[int, ...]:
	"""The pure-Python :func:`unrank_subset`, for checked arguments."""
	total = math.comb(n, k)
	r = total - 1 - rank  # colex rank of the mirrored subset
	mirrored = []
	d = n
	for i in range(k, 0, -1):
		d -= 1
		c = math.comb(d, i)
		while c > r:
			c = c * (d - i) // d
			d -= 1
		mirrored.append(d)
		r -= c
	return tuple(n - 1 - x for x in mirrored)


# -- the subset code U_[S]^k ------------------------------------------------------


def subset_length(n: int, k: int, theoretical: bool = False) -> int | float:
	"""Length of a ``k``-subset of ``0 .. n-1`` under the fixed-length subset code."""
	return lg_binomial(n, k) if theoretical else ceil_lg_binomial(n, k)


def subset_encode(writer: BitWriter, subset: Iterable[int], n: int) -> None:
	"""Write the rank of ``subset`` in ``ceil(lg C(n, k))`` bits (``k`` is known)."""
	items = _sorted_subset(subset, n)
	writer.write(rank_subset(items, n), ceil_lg_binomial(n, len(items)))


def subset_decode(reader: BitReader, n: int, k: int) -> tuple[int, ...]:
	"""Read a ``k``-subset written by :func:`subset_encode`."""
	_check_nk(n, k)
	rank = reader.read(ceil_lg_binomial(n, k))
	if rank >= math.comb(n, k):
		raise DecodeError(f"subset rank {rank} is not below C({n}, {k})")
	return unrank_subset(rank, n, k)


# -- quasi-uniform finite-subset code (Chapter 3) ---------------------------------


def quasi_uniform_subset_length(subset: Iterable[int]) -> int:
	"""Length of a non-empty finite set of non-negative ints under the code below."""
	items = sorted(subset)
	if not items:
		raise CodeError("the quasi-uniform subset code needs a non-empty set")
	m = ceil_lg(items[-1] + 1)
	k = len(items)
	return _gamma_length(m + 1) + _gamma_length(k) + ceil_lg_binomial(1 << m, k)


def quasi_uniform_subset_encode(writer: BitWriter, subset: Iterable[int]) -> None:
	"""Write a non-empty finite set of non-negative ints.

	Sends ``gamma(m + 1)`` with ``m = ceil(lg(max + 1))``, then ``gamma(k)``, then
	the set's rank among the ``k``-subsets of ``0 .. 2^m - 1``. This is the
	Chapter 3 code with the corrections in the errata (items 3.2 and 3.4).
	"""
	items = sorted(subset)
	if not items or items[0] < 0:
		raise CodeError("the quasi-uniform subset code needs non-negative elements")
	m = ceil_lg(items[-1] + 1)
	gamma_encode(writer, m + 1)
	gamma_encode(writer, len(items))
	subset_encode(writer, items, 1 << m)


def quasi_uniform_subset_decode(reader: BitReader) -> tuple[int, ...]:
	"""Read a set written by :func:`quasi_uniform_subset_encode`."""
	m = gamma_decode(reader) - 1
	k = gamma_decode(reader)
	if k > 1 << m:
		raise DecodeError(f"a set of {k} elements cannot fit below 2^{m}")
	return subset_decode(reader, 1 << m, k)

"""Permutations of the vertices of a graph, such as its automorphisms."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

Permutation = tuple[int, ...]
"""``a[x]`` is where vertex ``x`` goes."""


def compose(a: Sequence[int], b: Sequence[int]) -> Permutation:
	"""First ``b``, then ``a``."""
	return tuple([a[x] for x in b])


def inverse(a: Sequence[int]) -> Permutation:
	out = [0] * len(a)
	for x, y in enumerate(a):
		out[y] = x
	return tuple(out)


def reduced(generators: Iterable[Permutation], n: int) -> list[Permutation]:
	"""At most ``n (n - 1) / 2`` permutations of ``0 .. n-1`` that generate the same
	group as ``generators`` (Sims' filter).

	One permutation is kept for each pair of the first point moved and where it
	goes. A second one with the same pair is replaced by its product with the
	inverse of the first, which moves only later points.
	"""
	kept: dict[tuple[int, int], tuple[Permutation, Permutation]] = {}
	for a in generators:
		while True:
			x = next((x for x in range(n) if a[x] != x), None)
			if x is None:
				break
			if (x, a[x]) not in kept:
				kept[x, a[x]] = (a, inverse(a))
				break
			a = compose(kept[x, a[x]][1], a)
	return [kept[key][0] for key in sorted(kept)]

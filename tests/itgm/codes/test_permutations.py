"""Tests for src/itgm/codes/permutations.py."""

from itertools import permutations

from itgm.codes.permutations import compose, inverse, reduced


def test_compose_and_inverse():
	a, b = (1, 2, 0, 3), (0, 3, 2, 1)
	assert compose(a, b) == (1, 3, 0, 2)  # first b, then a
	assert inverse(a) == (2, 0, 1, 3)
	assert compose(a, inverse(a)) == compose(inverse(a), a) == (0, 1, 2, 3)


def test_reduced_keeps_the_group_with_few_generators():
	everything = list(permutations(range(5)))
	kept = reduced(everything, 5)
	assert len(kept) == 10
	group = {tuple(range(5))}
	while (more := group | {compose(a, b) for a in kept for b in group}) != group:
		group = more
	assert group == set(everything)
	assert reduced([(0, 1, 2)], 3) == []

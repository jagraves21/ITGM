"""Which pattern a search takes next: random walks. ``test_miner`` has the order of the
other searches."""

from __future__ import annotations

import random

import pytest

from itgm import Graph
from itgm.mining.search import Known
from itgm.mining.waiting import Item, Random, RandomWalks


def test_random_numbers():
	# The first ones of SplitMix64 for the seed 1234567, from Rosetta Code.
	rng = Random(1234567)
	assert [rng.below(1 << 32) for _ in range(3)] == [
		6457827717110365317 >> 32,
		3203168211198807973 >> 32,
		9817491932198370423 >> 32,
	]
	rng = Random((1 << 64) - 1)
	counts = [0] * 7
	for _ in range(7000):
		counts[rng.below(7)] += 1
	assert min(counts) > 850


class Family:
	"""Patterns that come from each other, as in a search, made up at random."""

	def __init__(self, seed: int, draws: int) -> None:
		self.rng = random.Random(seed)
		self.levels: list[list[int]] = [[] for _ in range(6)]
		self.size: dict[int, int] = {}
		self.children: dict[int, set[int]] = {}
		self.waiting: set[int] = set()
		self.walks = RandomWalks(seed, draws)
		for size in (0, 1):
			self.add(self.new(size, 4))

	def new(self, size: int, most: int) -> list[int]:
		out = []
		for _ in range(self.rng.randint(0 if size > 1 else 1, most)):
			number = len(self.size)
			self.size[number] = size
			self.levels[size].append(number)
			self.waiting.add(number)
			out.append(number)
		return out

	def add(self, new: list[int], parent: int | None = None, old: tuple = ()) -> None:
		children = {*new, *old}
		if parent is not None:
			self.children[parent] = children
		items = [
			Item((-x % 5,), Known(x, Graph(1), None), self.size[x], 1) for x in new
		]
		self.walks.add(sorted(items), parent, children)

	def extend(self, number: int) -> None:
		size = self.size[number] + 1
		if size == len(self.levels):
			self.add([], number)
			return
		known = self.levels[size]
		old = self.rng.sample(known, self.rng.randint(0, min(2, len(known))))
		self.add(self.new(size, 3), number, tuple(old))

	def open(self, number: int) -> set[int]:
		"""The waiting patterns that a walk from here can come to first."""
		if number in self.waiting:
			return {number}
		return set().union(*map(self.open, self.children.get(number, ())))


@pytest.mark.parametrize("draws", [1, 3, 1000])
def test_random_walks(draws):
	for seed in range(60):
		family = Family(seed, draws)
		taken, last, went_on = [], None, 0
		while len(family.walks):
			assert len(family.walks) == len(family.waiting)
			x = family.walks.next
			assert family.walks.next is x
			assert family.walks.take() is x
			if last is not None and (there := family.open(last)):
				assert x.number in there
				went_on += 1
			family.waiting.remove(x.number)
			taken.append(x.number)
			last = x.number
			if family.rng.random() < 0.1:
				family.children[last] = set()
				family.walks.left_out(last)
			else:
				family.extend(last)
		assert sorted(taken) == list(family.size)
		assert not family.waiting
		assert not family.walks._ranks and not family.walks._parents
		assert not family.walks._children and not family.walks._start


def test_more_draws_go_to_better_patterns():
	def first(draws: int, seed: int) -> int:
		walks = RandomWalks(seed, draws)
		known = [Known(i, Graph(1), None) for i in range(20)]
		walks.add([Item((i,), known[i], 0, 1) for i in range(20)], None, range(20))
		return walks.next.number

	means = [sum(first(m, seed) for seed in range(300)) / 300 for m in (1, 4, 1000)]
	assert 8 < means[0] < 11
	assert 2 < means[1] < 5
	assert means[2] == 0

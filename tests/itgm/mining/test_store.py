"""Tests for src/itgm/mining/store.py."""

import pytest

from itgm.compression import Instance
from itgm.mining.store import InstanceList, MemoryStore


def test_instance_list():
	x = InstanceList(3, 2, [(4, 5, 6, 9, 1), (7, 5, 6, 3, 2)])
	assert len(x) == 2
	assert list(x) == [Instance([4, 5, 6], [9, 1]), Instance([7, 5, 6], [3, 2])]
	assert x[1] == x[-1] == list(x)[1]
	assert x[:1] == [x[0]]
	assert list(x.rows())[1] == x.row(1) == ((7, 5, 6), (3, 2))
	assert x.smallest() == (1, 9)
	for i in (2, -3):
		with pytest.raises(IndexError, match="no instance"):
			x[i]


def test_instance_list_without_edges():
	x = InstanceList(1, 0, [(3,), (5,)])
	assert list(x) == [Instance([3]), Instance([5])]
	assert x.smallest() == (3,)
	assert len(InstanceList(2, 1)) == 0


def test_memory_store():
	store, x = MemoryStore(), InstanceList(1, 0, [(3,)])
	store.save(7, x)
	assert store.load(7) is x
	store.drop(7)
	with pytest.raises(KeyError):
		store.load(7)

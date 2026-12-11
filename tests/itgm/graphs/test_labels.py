"""Tests for src/itgm/graphs/labels.py."""

import pytest

from itgm.errors import GraphError
from itgm.graphs.labels import Alphabets, LabelMap, LabelMaps, Part


class TestAlphabets:
	def test_defaults(self):
		assert Alphabets() == Alphabets(0, 0, 0)

	def test_size(self):
		a = Alphabets(1, 2, 3)
		assert [a.size(p) for p in Part] == [1, 2, 3]

	def test_extend(self):
		a = Alphabets(1, 2, 3)
		assert a.extend(Part.UNDIRECTED, 4) == Alphabets(1, 6, 3)
		assert a.extend(Part.VERTEX, 0) == a

	@pytest.mark.parametrize("bad", [-1, 1.0, True, "2"])
	def test_rejects_bad_sizes(self, bad):
		with pytest.raises(GraphError):
			Alphabets(vertex=bad)

	def test_rejects_bad_extend(self):
		with pytest.raises(GraphError):
			Alphabets().extend(Part.VERTEX, -1)

	def test_hashable(self):
		assert len({Alphabets(1), Alphabets(1), Alphabets(2)}) == 2


class TestLabelMap:
	def test_two_way(self):
		m = LabelMap.from_names(["C", "H", "O"])
		assert len(m) == 3
		assert m.name(1) == "H"
		assert m.index("O") == 2
		assert "C" in m and "N" not in m
		assert list(m) == ["C", "H", "O"]
		assert m.names == ("C", "H", "O")

	def test_extend(self):
		m = LabelMap(["a"]).extend(["b", "c"])
		assert m == LabelMap(["a", "b", "c"])
		assert m.index("c") == 2

	def test_duplicates_rejected(self):
		with pytest.raises(GraphError, match="duplicate"):
			LabelMap(["a", "b", "a"])
		with pytest.raises(GraphError):
			LabelMap(["a"]).extend(["a"])

	def test_missing(self):
		m = LabelMap(["a"])
		with pytest.raises(GraphError):
			m.name(1)
		with pytest.raises(GraphError):
			m.name(-1)
		with pytest.raises(GraphError):
			m.index("b")

	def test_non_string_names(self):
		m = LabelMap([10, (1, 2)])
		assert m.index((1, 2)) == 1

	def test_equality_and_hash(self):
		assert LabelMap(["a"]) == LabelMap(["a"])
		assert LabelMap(["a"]) != LabelMap(["b"])
		assert hash(LabelMap(["a"])) == hash(LabelMap(["a"]))
		assert repr(LabelMap(["a"])) == "LabelMap(['a'])"


class TestLabelMaps:
	def test_get(self):
		v, d = LabelMap(["x"]), LabelMap(["y"])
		maps = LabelMaps(vertex=v, directed=d)
		assert maps.get(Part.VERTEX) is v
		assert maps.get(Part.UNDIRECTED) is None
		assert maps.get(Part.DIRECTED) is d

	def test_rejects_non_maps(self):
		with pytest.raises(GraphError):
			LabelMaps(vertex=["a"])

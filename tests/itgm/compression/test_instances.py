"""Tests for src/itgm/compression/instances.py."""

import pytest

from itgm import Alphabets, Graph, GraphType, Labeling, UndirectedEdge
from itgm.compression import Instance, check_instances, check_pattern
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)


def test_instance_normalizes_and_checks():
	inst = Instance([3, 1], (0,))
	assert inst.vertices == (3, 1) and inst.edges == (0,)
	assert repr(inst) == "Instance(vertices=[3, 1], edges=[0])"
	with pytest.raises(CompressionError):
		Instance([-1])
	with pytest.raises(CompressionError):
		Instance([True])
	with pytest.raises(CompressionError):
		Instance(5)


def test_thesis_instances_are_valid():
	d, h = thesis_data(), thesis_pattern()
	check_pattern(h, d, d.minimal_type())
	check_instances(d, h, thesis_instances(), d.minimal_type())


@pytest.mark.parametrize(
	("instance", "message"),
	[
		(Instance([0, 1, 2], [1, 2, 3, 4]), "maps 3 vertices"),
		(Instance([0, 1, 2, 3], [1, 2, 3]), "maps 3 edges"),
		(Instance([0, 1, 2, 30], [1, 2, 3, 4]), "no vertex 30"),
		(Instance([0, 1, 2, 3], [1, 2, 3, 40]), "no edge 40"),
		(Instance([0, 1, 2, 0], [1, 2, 3, 4]), "twice"),
		(Instance([0, 1, 2, 3], [1, 1, 3, 4]), "uses an edge twice"),
		(Instance([0, 2, 1, 3], [2, 1, 4, 3]), "does not match the labels"),
		(Instance([0, 1, 2, 3], [2, 1, 3, 4]), "not the image of pattern edge 0"),
		(Instance([0, 1, 2, 3], [0, 2, 3, 4]), "not the image of pattern edge 0"),
	],
)
def test_bad_instances(instance, message):
	d, h = thesis_data(), thesis_pattern()
	with pytest.raises(CompressionError, match=message):
		check_instances(d, h, [instance], d.minimal_type())


def test_overlapping_instances():
	d, h = thesis_data(), thesis_pattern()
	a, b = thesis_instances()
	# M'_2 on c, d, e, f shares c and d with M'_1.
	other = Instance([4, 5, 2, 3], [6, 5, 7, 4])
	check_instances(d, h, [b, other], d.minimal_type())
	with pytest.raises(CompressionError, match="instances 0 and 1"):
		check_instances(d, h, [a, other], d.minimal_type())


def test_edge_labels_must_match():
	d, h = thesis_data(), thesis_pattern()
	# Swapping x and y maps pattern edge xz (tau) onto cd (tau) but y is gamma.
	with pytest.raises(CompressionError):
		check_instances(d, h, [Instance([0, 2, 1, 3], [2, 1, 4, 3])], d.minimal_type())


def test_multi_labels_may_be_a_superset():
	t = GraphType(vertex_labeling=Labeling.MULTI, undirected_labeling=Labeling.MULTI)
	a = Alphabets(3, 3, 0)
	d = Graph(2, [UndirectedEdge({0, 1}, {0, 2})], [{0, 1}, {2}], a)
	h = Graph(2, [UndirectedEdge({0, 1}, {0})], [{0}, {2}], a)
	check_instances(d, h, [Instance([0, 1], [0])], t)
	with pytest.raises(CompressionError, match="vertex 1"):
		check_instances(d, h, [Instance([1, 0], [0])], t)
	single = GraphType(
		vertex_labeling=Labeling.SINGLE, undirected_labeling=Labeling.MULTI
	)
	d1 = Graph(2, [UndirectedEdge({0, 1}, {0, 2})], [{0}, {2}], a)
	h1 = Graph(2, [UndirectedEdge({0, 1}, {0})], [{1}, {2}], a)
	with pytest.raises(CompressionError, match="vertex 0"):
		check_instances(d1, h1, [Instance([0, 1], [0])], single)


def test_check_pattern():
	d, h = thesis_data(), thesis_pattern()
	with pytest.raises(CompressionError, match="must be a Graph"):
		check_pattern("H", d, d.minimal_type())
	with pytest.raises(CompressionError, match="does not fit"):
		check_pattern(h, d, GraphType())
	big = Graph(1, [], [{5}])
	with pytest.raises(CompressionError, match="alphabet"):
		check_pattern(big, d, d.minimal_type())
	with pytest.raises(CompressionError, match="not an Instance"):
		check_instances(d, h, [(0, 1, 2, 3)], d.minimal_type())

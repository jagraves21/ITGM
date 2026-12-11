"""Tests for src/itgm/codes/components.py."""

from dataclasses import replace

from itgm import Alphabets, Directedness, GraphType, Labeling, Part
from itgm.codes.components import GraphStats, MultiLabels, label_component
from itgm.codes.graph_code import GraphCode
from tests.itgm.codes import thesis


def test_stats_of_mixed_example():
	s = GraphStats.of(thesis.mixed())
	assert (s.num_vertices, s.num_undirected, s.num_directed) == (4, 3, 3)
	assert (s.ones_plus, s.ones_minus) == (9, 3)
	assert s.label_sizes[Part.VERTEX] == ((0, 4),)
	assert s.count(Part.DIRECTED) == 3


def test_stats_of_labeled_example():
	s = GraphStats.of(thesis.labeled_mixed())
	assert s.label_sizes[Part.UNDIRECTED] == ((1, 3),)


def test_label_component_choice():
	assert label_component(Part.VERTEX, Labeling.NONE) is None
	assert isinstance(label_component(Part.VERTEX, Labeling.MULTI), MultiLabels)


def test_length_of_matches_length():
	g = thesis.labeled_mixed()
	code = GraphCode(g.minimal_type(), g.alphabets)
	assert code.length_of(GraphStats.of(g)) == code.length(g)


def test_multi_labels_of_empty_part_cost_one_bit():
	g = thesis.simple()
	base = GraphCode(GraphType(), Alphabets()).length(g)
	t = replace(GraphType(), directedness=Directedness.MIXED)
	tm = replace(t, directed_labeling=Labeling.MULTI)
	assert GraphCode(t, Alphabets()).length(g) == base + 1
	assert GraphCode(tm, Alphabets()).length(g) == base + 2
	assert GraphCode(tm, Alphabets()).decode(GraphCode(tm, Alphabets()).encode(g))


def test_theoretical_single_labels():
	g = thesis.labeled_simple()
	code = GraphCode(g.minimal_type(), Alphabets(3, 2, 0))
	exact = code.length(g)
	approx = code.length(g, theoretical=True)
	assert approx < exact

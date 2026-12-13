"""Tests for src/itgm/compression/scheme.py."""

import pytest

from itgm import Alphabets, Directedness, Graph, GraphType, Labeling, Part
from itgm.compression import Mode, Scheme
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import thesis_data, thesis_pattern


def test_mode_of():
	assert Mode.of("lossless") is Mode.LOSSLESS
	assert Mode.of("non-collapsing") is Mode.NON_COLLAPSING
	assert Mode.of(Mode.COLLAPSING) is Mode.COLLAPSING
	with pytest.raises(CompressionError, match="unknown compression mode"):
		Mode.of("strong")


def test_thesis_layout():
	d, h = thesis_data(), thesis_pattern()
	s = Scheme.of(h, d.minimal_type(), d.alphabets, "lossless")
	# Vertices: alpha, beta, gamma, then Lambda and beta (bridge).
	assert (s.lam, s.bridge) == (3, 4)
	# Undirected: omega, then ports w, x, y, z.
	assert s.port(Part.UNDIRECTED, 0) == 1
	# Directed: sigma, tau, omega, then tail ports, then head ports.
	assert s.port(Part.DIRECTED, 0) == 3
	assert s.port(Part.DIRECTED, 0, head=True) == 7
	assert s.compressed_alphabets == Alphabets(5, 5, 11)
	t = s.compressed_type
	assert t.multi and t.loops and not t.hyper
	assert t.directedness is Directedness.MIXED
	assert t.vertex_labeling is Labeling.SINGLE
	assert t.undirected_labeling is t.directed_labeling is Labeling.MULTI


def test_lossy_layouts():
	d, h = thesis_data(), thesis_pattern()
	for mode in (Mode.COLLAPSING, Mode.NON_COLLAPSING):
		s = Scheme.of(h, d.minimal_type(), d.alphabets, mode)
		assert s.bridge is None
		assert s.compressed_alphabets == Alphabets(4, 1, 3)
	collapsing = Scheme.of(h, d.minimal_type(), d.alphabets, Mode.COLLAPSING)
	assert collapsing.compressed_type == GraphType(
		directedness=Directedness.MIXED,
		vertex_labeling=Labeling.SINGLE,
		undirected_labeling=Labeling.SINGLE,
		directed_labeling=Labeling.SINGLE,
	)


def test_multi_labeled_layout():
	t = GraphType(
		directedness=Directedness.MIXED,
		vertex_labeling=Labeling.MULTI,
		undirected_labeling=Labeling.MULTI,
		directed_labeling=Labeling.MULTI,
	)
	a = Alphabets(4, 2, 3)
	from itgm import DirectedEdge, UndirectedEdge

	h = Graph(
		2,
		[UndirectedEdge({0, 1}, {0}), DirectedEdge(0, 1, {1}), DirectedEdge(1, 0, {2})],
		[{0}, {1}],
		a,
	)
	s = Scheme.of(h, t, a)
	# Undirected: 2 own, 2 ports, 1 pattern edge, 4 vertex-label copies.
	assert s.pattern_edge_index[0] == (Part.UNDIRECTED, 4)
	assert s.copies == (Part.UNDIRECTED, 5)
	# Directed: 3 own, 2 tail ports, 2 head ports, 2 pattern edges.
	assert s.pattern_edge_index[1] == (Part.DIRECTED, 7)
	assert s.pattern_edge_index[2] == (Part.DIRECTED, 8)
	assert s.compressed_alphabets == Alphabets(6, 9, 9)
	assert s.compressed_type.vertex_labeling is Labeling.MULTI


def test_directed_data_hosts_vertex_label_copies():
	t = GraphType(
		directedness=Directedness.DIRECTED,
		vertex_labeling=Labeling.MULTI,
	)
	h = Graph(1, [], [{0}], Alphabets(2, 0, 0))
	s = Scheme.of(h, t, Alphabets(2, 0, 0))
	# Directed: label 0 (the view), tail port, head port, then copies.
	assert s.copies == (Part.DIRECTED, 3)
	assert s.compressed_alphabets == Alphabets(4, 0, 5)


def test_unlabeled_parts_are_viewed_with_label_zero():
	h = Graph(2)
	s = Scheme.of(h, GraphType(), Alphabets())
	assert (s.vertex_base, s.lam, s.bridge) == (1, 1, 2)
	assert s.view_vertex_labels(frozenset()) == {0}
	assert s.view_edge_labels(Part.UNDIRECTED, frozenset()) == {0}
	assert s.unview_edge_labels(Part.UNDIRECTED, frozenset({0})) == set()
	assert s.compressed_alphabets == Alphabets(3, 3, 0)
	lossy = Scheme.of(h, GraphType(), Alphabets(), Mode.NON_COLLAPSING)
	assert lossy.view_edge_labels(Part.UNDIRECTED, frozenset()) == set()
	assert lossy.compressed_alphabets == Alphabets(2, 0, 0)

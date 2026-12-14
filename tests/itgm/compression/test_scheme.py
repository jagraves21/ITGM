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
	assert Mode.of("lossless-ports") is Mode.LOSSLESS_PORTS
	assert [m for m in Mode if m.lossless] == [Mode.LOSSLESS, Mode.LOSSLESS_PORTS]
	with pytest.raises(CompressionError, match="unknown compression mode"):
		Mode.of("strong")


@pytest.mark.parametrize("mode", [Mode.COLLAPSING, Mode.NON_COLLAPSING, Mode.LOSSLESS])
def test_thesis_scheme(mode):
	d, h = thesis_data(), thesis_pattern()
	s = Scheme.of(h, d.minimal_type(), d.alphabets, mode)
	# Vertices: alpha, beta, gamma, then Λ; edge labels are unchanged.
	assert s.lam == 3
	assert s.compressed_alphabets == Alphabets(4, 1, 3)
	t = s.compressed_type
	assert t.directedness is Directedness.MIXED and not t.hyper
	assert t.vertex_labeling is Labeling.SINGLE
	assert t.undirected_labeling is t.directed_labeling is Labeling.SINGLE
	collapsing = mode is Mode.COLLAPSING
	assert t.multi is not collapsing and t.loops is not collapsing


def test_unlabeled_vertices_are_viewed_with_label_zero():
	s = Scheme.of(Graph(2), GraphType(), Alphabets())
	assert s.lam == 1
	assert s.compressed_alphabets == Alphabets(2, 0, 0)
	assert s.view_vertex_labels(frozenset()) == {0}
	assert s.unview_vertex_labels(frozenset({0})) == set()
	assert s.compressed_type.vertex_labeling is Labeling.SINGLE


def test_multi_labeled_parts():
	t = GraphType(vertex_labeling=Labeling.MULTI, undirected_labeling=Labeling.SINGLE)
	s = Scheme.of(Graph(1, [], [{0}]), t, Alphabets(2, 1, 0))
	assert s.multi_labeled(Part.VERTEX)
	assert not s.multi_labeled(Part.UNDIRECTED)
	assert s.view_vertex_labels(frozenset({0, 1})) == {0, 1}
	assert s.compressed_type.vertex_labeling is Labeling.MULTI
	assert s.compressed_alphabets == Alphabets(3, 1, 0)

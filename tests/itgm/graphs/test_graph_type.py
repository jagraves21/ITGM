"""Tests for src/itgm/graphs/graph_type.py."""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm.errors import GraphError
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Part

D = Directedness
L = Labeling


class TestDirectedness:
	def test_order(self):
		assert D.UNDIRECTED <= D.MIXED and D.DIRECTED <= D.MIXED
		assert D.UNDIRECTED <= D.UNDIRECTED
		assert not D.UNDIRECTED <= D.DIRECTED
		assert not D.DIRECTED <= D.UNDIRECTED
		assert not D.MIXED <= D.DIRECTED

	def test_join(self):
		assert D.UNDIRECTED | D.UNDIRECTED is D.UNDIRECTED
		assert D.UNDIRECTED | D.DIRECTED is D.MIXED
		assert D.DIRECTED | D.MIXED is D.MIXED


class TestLabeling:
	@pytest.mark.parametrize(
		("labeling", "fits"),
		[
			(L.NONE, [True, False, False]),
			(L.SINGLE, [False, True, False]),
			(L.MULTI, [False, True, True]),
		],
	)
	def test_fits(self, labeling, fits):
		assert [labeling.fits(k) for k in (0, 1, 2)] == fits

	def test_of_sizes(self):
		assert L.of_sizes([]) is L.NONE
		assert L.of_sizes([0, 0]) is L.NONE
		assert L.of_sizes([1, 1]) is L.SINGLE
		assert L.of_sizes([1, 3]) is L.MULTI

	def test_of_sizes_rejects_partial_labeling(self):
		with pytest.raises(GraphError):
			L.of_sizes([0, 1])

	def test_order(self):
		assert L.NONE < L.SINGLE < L.MULTI


types = st.builds(
	GraphType,
	directedness=st.sampled_from(D),
	hyper=st.booleans(),
	multi=st.booleans(),
	loops=st.booleans(),
	vertex_labeling=st.sampled_from(L),
	undirected_labeling=st.sampled_from(L),
	directed_labeling=st.sampled_from(L),
)


class TestGraphType:
	def test_default_is_simple(self):
		assert GraphType() == GraphType.simple()
		assert GraphType.simple() <= GraphType.general()

	def test_general_is_top(self):
		g = GraphType.general()
		assert g.directedness is D.MIXED
		assert g.hyper and g.multi and g.loops
		assert all(g.labeling(p) is L.MULTI for p in Part)

	def test_labeling_by_part(self):
		t = GraphType(vertex_labeling=L.SINGLE, directed_labeling=L.MULTI)
		assert t.labeling(Part.VERTEX) is L.SINGLE
		assert t.labeling(Part.UNDIRECTED) is L.NONE
		assert t.labeling(Part.DIRECTED) is L.MULTI

	def test_incomparable(self):
		a = GraphType(directedness=D.DIRECTED)
		b = GraphType(hyper=True)
		assert not a <= b and not b <= a
		assert not a < b and not a > b
		assert a | b == GraphType(directedness=D.MIXED, hyper=True)

	def test_strict_order(self):
		a, b = GraphType(), GraphType(loops=True)
		assert a < b and b > a and b >= a
		assert not a < a

	@pytest.mark.parametrize(
		"kwargs",
		[
			{"directedness": "mixed"},
			{"hyper": 1},
			{"vertex_labeling": 2},
		],
	)
	def test_rejects_bad_flags(self, kwargs):
		with pytest.raises(GraphError):
			GraphType(**kwargs)

	def test_compare_other_types(self):
		assert GraphType() != "simple"
		with pytest.raises(TypeError):
			GraphType() <= 3  # noqa: B015

	@given(types, types)
	def test_join_is_least_upper_bound(self, a, b):
		j = a | b
		assert a <= j and b <= j
		assert j == b | a
		# Lowering any flag of the join drops it below a or b.
		for field, low in [("hyper", False), ("multi", False), ("loops", False)]:
			if getattr(j, field):
				lower = replace(j, **{field: low})
				assert not (a <= lower and b <= lower)

	@given(types)
	def test_bounds(self, t):
		assert t <= GraphType.general()
		bottom = GraphType(directedness=t.directedness)
		assert bottom <= t
		assert GraphType.simple() <= t or t.directedness is D.DIRECTED
		assert t | t == t

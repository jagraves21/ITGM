"""Tests for src/itgm/mining/scoring.py."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm.codes import length
from itgm.compression import Method, Mode, mdl_score
from itgm.errors import CompressionError, MiningError
from itgm.mining import scoring
from itgm.mining.extend import Extender
from itgm.mining.scoring import Scorer, _two_disjoint
from itgm.mining.store import InstanceList
from tests.itgm.mining.helpers import (
	complete,
	most_disjoint,
	single_label_graphs,
	undirected,
)

SETS = st.lists(st.frozensets(st.integers(0, 7), min_size=1, max_size=4), min_size=1)


@settings(max_examples=300)
@given(SETS)
def test_two_disjoint(sets):
	sets = list(set(sets))
	assert _two_disjoint(sets) == (most_disjoint(sets) >= 2)


def test_two_disjoint_when_every_pair_meets_without_a_common_vertex():
	lines = [{0, 1, 2}, {0, 3, 4}, {0, 5, 6}, {1, 3, 5}, {1, 4, 6}, {2, 3, 6}]
	lines = [frozenset(x) for x in [*lines, {2, 4, 5}]]  # the Fano plane
	assert not _two_disjoint(lines)
	assert _two_disjoint([*lines, frozenset({1, 2, 3}), frozenset({4, 5, 6})])


@given(single_label_graphs(max_vertices=8), st.integers(1, 4))
def test_has_disjoint(data, minimum):
	scorer, x = Scorer(data), Extender(data)
	for graph, instances in (*x.single_vertices(), *x.single_edges()):
		most = most_disjoint([frozenset(v) for v, _ in instances.rows()])
		assert scorer.has_disjoint(graph, instances, minimum) == (most >= minimum)


def test_an_unsettled_minimum_keeps_the_pattern(monkeypatch):
	data = complete(7)  # 3 disjoint edges, and no more
	((graph, instances),) = Extender(data).single_edges()
	scorer = Scorer(data)
	assert scorer.has_disjoint(graph, instances, 3)
	assert not scorer.has_disjoint(graph, instances, 4)
	assert scorer.has_disjoint(graph, instances, 4, limit=0)


@pytest.mark.parametrize("mode", Mode)
def test_lengths_are_those_of_mdl_score(mode):
	data = undirected(7, [(0, 1), (1, 2), (3, 4), (4, 5), (5, 6), (0, 3)])
	((graph, instances),) = Extender(data).single_edges()
	for theoretical in (False, True):
		scorer = Scorer(data, mode, theoretical=theoretical)
		assert scorer.uncompressed == length(data, theoretical=theoretical)
		for method in Method:
			chosen = scorer.select(graph, instances, method)
			score = mdl_score(
				data, graph, chosen.instances, mode, theoretical=theoretical
			)
			assert score.pattern == scorer.pattern_length(graph)
			assert score.data == pytest.approx(chosen.length)


def test_selections():
	data = undirected(2, [(0, 1)])
	assert Scorer(data).method is Method.GREEDY
	assert Scorer(data).two_stage
	for method in Method:
		scorer = Scorer(data, selection=method.value)
		assert scorer.method is method
		assert not scorer.two_stage
	assert scoring.SELECTIONS == ("two-stage", "greedy", "swaps", "exact", "auto")
	with pytest.raises(MiningError, match="unknown selection 'best'"):
		Scorer(data, selection="best")
	with pytest.raises(CompressionError, match="unknown compression mode"):
		Scorer(data, "best")


def test_too_few_instances():
	data = undirected(2, [(0, 1)])
	((graph, _),) = Extender(data).single_edges()
	assert not Scorer(data).has_disjoint(graph, InstanceList(2, 1), 1)

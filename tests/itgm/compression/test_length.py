"""Tests for src/itgm/compression/length.py."""

import math

import pytest
from hypothesis import given

from itgm.codes import CodeConfig, GraphCode, GraphStats
from itgm.codes.integers import EliasGamma
from itgm.compression import (
	Mode,
	Score,
	compress,
	compressed_length,
	compressed_stats,
	mdl_score,
)
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases


def real_length(c, config=None, theoretical=False):
	code = GraphCode(c.graph_type, c.graph.alphabets, config or CodeConfig())
	return code.length(c.graph, theoretical)


@given(compression_cases())
def test_stats_match_the_compressed_graph(case):
	d, h, instances = case
	for mode in Mode:
		c = compress(d, h, instances, mode)
		stats, t = compressed_stats(d, h, instances, mode)
		assert stats == GraphStats.of(c.graph)
		assert t == c.graph_type


@given(compression_cases(simple=True))
def test_stats_match_on_simple_graphs(case):
	d, h, instances = case
	for mode in Mode:
		c = compress(d, h, instances, mode)
		assert compressed_stats(d, h, instances, mode) == (
			GraphStats.of(c.graph),
			c.graph_type,
		)


@given(compression_cases())
def test_length_is_the_codeword_length(case):
	d, h, instances = case
	for mode in Mode:
		c = compress(d, h, instances, mode)
		assert compressed_length(d, h, instances, mode) == real_length(c)
		assert math.isclose(
			compressed_length(d, h, instances, mode, theoretical=True),
			real_length(c, theoretical=True),
		)


def test_thesis_lengths():
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	lengths = {m: compressed_length(d, h, inst, m) for m in Mode}
	assert lengths[Mode.COLLAPSING] < lengths[Mode.NON_COLLAPSING]
	assert lengths[Mode.NON_COLLAPSING] < lengths[Mode.LOSSLESS]
	gamma = CodeConfig(integer_code=EliasGamma())
	c = compress(d, h, inst)
	assert compressed_length(d, h, inst, config=gamma) == real_length(c, gamma)


def test_mdl_score():
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	s = mdl_score(d, h, inst)
	code = GraphCode(d.minimal_type(), d.alphabets)
	assert s == Score(
		pattern=code.length(h),
		data=compressed_length(d, h, inst),
		uncompressed=code.length(d),
	)
	assert s.total == s.pattern + s.data
	assert s.ratio == pytest.approx(s.total / s.uncompressed)
	t = mdl_score(d, h, inst, "collapsing", theoretical=True)
	assert isinstance(t.total, float)


def test_unchecked_calls_give_the_same_length():
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	assert compressed_length(d, h, inst, check=False) == compressed_length(d, h, inst)

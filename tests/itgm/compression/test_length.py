"""Tests for src/itgm/compression/length.py."""

import math

import pytest
from hypothesis import given, settings

from itgm import Part
from itgm.codes import CodeConfig, GraphCode, GraphStats
from itgm.codes.integers import EliasGamma
from itgm.compression import (
	Mode,
	Score,
	compress,
	compressed_length,
	compressed_stats,
	encode_compressed,
	mdl_score,
)
from itgm.compression.attachments import (
	choices,
	end_sizes,
	extra_length,
	lam_vertices,
)
from itgm.compression.header import header_length
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases


def attachments_length(c, theoretical):
	"""The attachments' length, counted straight from the attachments."""
	if c.attachments is None:
		return 0
	p = c.pattern.num_vertices
	total = 0
	for edge, sides in zip(c.graph.edges, c.attachments.ends, strict=True):
		size = len(edge.vertices) if edge.part is Part.UNDIRECTED else 0
		n = choices(p, *end_sizes(c.scheme, edge.part, size))
		bits = math.log2(n) if theoretical else math.ceil(math.log2(n))
		total += bits * sum(len(side) for side in sides)
	k = len(lam_vertices(c.graph, c.scheme))
	return total + extra_length(c.scheme, c.attachments.extra.values(), k, theoretical)


def real_length(c, config=None, theoretical=False):
	"""The length of the compressed graph's codeword, plus header and attachments."""
	code = GraphCode(c.graph_type, c.graph.alphabets, config or CodeConfig())
	header = 0
	if c.mode.lossless:
		header = header_length(c.scheme.data_type, c.mode is Mode.LOSSLESS_PORTS)
	return (
		header + code.length(c.graph, theoretical) + attachments_length(c, theoretical)
	)


@settings(max_examples=25)
@given(compression_cases(max_extra_edges=5))
def test_length_is_the_length_of_the_codeword(case):
	d, h, instances = case
	for mode in Mode:
		c = compress(d, h, instances, mode)
		assert len(encode_compressed(c)) == compressed_length(d, h, instances, mode)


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

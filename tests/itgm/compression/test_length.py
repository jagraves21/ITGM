"""Tests for src/itgm/compression/length.py."""

import math
import re
from collections import Counter
from dataclasses import replace

import pytest
from hypothesis import given, settings

from itgm import DirectedEdge, Directedness, Graph, Part
from itgm.codes import CodeConfig, GraphCode, GraphStats
from itgm.codes.integers import EliasGamma
from itgm.codes.matrix import K, KMinusNPlus1, KPlus1
from itgm.compression import (
	Instance,
	Mode,
	Score,
	compress,
	compressed_length,
	compressed_stats,
	encode_compressed,
	mdl_score,
	select_instances,
)
from itgm.compression.attachments import (
	choices,
	end_sizes,
	extra_length,
	lam_vertices,
)
from itgm.compression.header import header_length
from itgm.errors import CompressionError
from tests.itgm.compression.helpers import (
	choice_example,
	hypergraph_example,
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


def subdue_length(g: Graph) -> list[float]:
	"""SUBDUE's vbits, rbits and ebits (Chapter 4) of a graph of labeled arcs."""
	arcs = [e for e in g.edges if isinstance(e, DirectedEdge)]
	assert len(arcs) == g.num_edges()
	multiplicity = Counter((min(e.tail), min(e.head)) for e in arcs)
	degree = Counter(t for t, _ in multiplicity)
	n, b, m = g.num_vertices, max(degree.values()), max(multiplicity.values())
	# Vertex and edge labels are distinct symbols.
	labels = len(frozenset().union(*g.vertex_labels))
	labels += len(frozenset().union(*(e.labels for e in arcs)))
	return [
		math.log2(n) + n * math.log2(labels),
		(n + 1) * math.log2(b + 1)
		+ sum(math.log2(math.comb(n, degree[v])) for v in range(n)),
		math.log2(m) * (1 + len(multiplicity)) + len(arcs) * (1 + math.log2(labels)),
	]


def test_thesis_choice_subdue_lengths():
	"""Example 7.2 with M''_3 and M''_4 corrected."""
	d, h, instances = choice_example()
	lg5, lg6 = math.log2(5), math.log2(6)
	expected = [
		(2 + 4 * lg5, 16, 12 + 6 * lg5),
		(2 + 4 * lg5, 16, 12 + 6 * lg5),
		(2 + 4 * lg5, 14 + lg6, 6 + 6 * lg5),  # printed: 14 + lg 5
		(2 + 4 * lg5, 16, 12 + 6 * lg5),  # printed: 14
	]
	for instance, lengths in zip(instances, expected, strict=True):
		g = compress(d, h, [instance], "non-collapsing").graph
		assert subdue_length(g) == pytest.approx(lengths)


@pytest.mark.parametrize(
	("count_code", "choice", "hypergraph"),
	[
		(KMinusNPlus1(), 63, (36, 38)),  # the errata's count code
		(KPlus1(), 71, (38, 40)),  # as printed
		(K(), 71, (38, 38)),
	],
	ids=lambda x: getattr(x, "name", None),
)
def test_thesis_new_code_lengths(count_code, choice, hypergraph):
	"""Examples 7.2 and 7.3 under the thesis's code for labeled mixed graphs."""
	config = CodeConfig(count_code, integer_code=EliasGamma())

	def lengths(example):
		d, h, instances = example
		t = replace(d.minimal_type(), directedness=Directedness.MIXED)
		return tuple(
			compressed_length(d, h, [i], "non-collapsing", t, config=config)
			for i in instances
		)

	assert lengths(choice_example()) == (choice,) * 4
	assert lengths(hypergraph_example()) == hypergraph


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


@pytest.mark.parametrize(
	("instance", "message"),
	[
		(Instance([0, 1], [1, 2, 3, 4]), "instance 0 maps 2 vertices"),
		(Instance([0, 1, 2, 3], [1]), "instance 0 maps 1 edges"),
		(Instance([0, 1, 2, 99], [1, 2, 3, 4]), "instance 0: no vertex 99 in the data"),
		(Instance([0, 1, 2, 3], [1, 2, 3, 99]), "instance 0: no edge 99 in the data"),
		(
			Instance([0, 1, 2, 2**40], [1, 2, 3, 4]),
			"instance 0: no vertex 1099511627776",
		),
		("abc", "instance 0 is not an Instance: 'abc'"),
	],
)
def test_malformed_instances_fail_without_check(instance, message):
	d, h = thesis_data(), thesis_pattern()
	calls = (compressed_length, compressed_stats, mdl_score, compress, select_instances)
	for call in calls:
		for _ in range(2):  # the second length of a graph can take another path
			with pytest.raises(CompressionError, match=re.escape(message)):
				call(d, h, [instance], check=False)


def test_repeated_instances_fail_without_check():
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	for _ in range(2):
		with pytest.raises(CompressionError, match="the instances overlap"):
			compressed_length(d, h, inst[:1] * 5, check=False)


def test_unchecked_calls_give_the_same_length():
	d, h, inst = thesis_data(), thesis_pattern(), thesis_instances()
	assert compressed_length(d, h, inst, check=False) == compressed_length(d, h, inst)

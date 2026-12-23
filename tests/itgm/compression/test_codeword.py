"""Tests for src/itgm/compression/codeword.py."""

import pytest
from hypothesis import given, settings

from itgm.codes import CodeConfig, is_isomorphic
from itgm.codes.integers import EliasGamma
from itgm.compression import compress, decode_compressed, encode_compressed
from itgm.errors import DecodeError
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases


@settings(max_examples=30)
@given(compression_cases(max_extra_edges=5))
def test_the_receiver_rebuilds_the_data(case):
	d, h, instances = case
	bits = encode_compressed(compress(d, h, instances))
	assert is_isomorphic(decode_compressed(bits, h, d.minimal_type(), d.alphabets), d)


@pytest.mark.parametrize("form", ["refined", "lexmin"])
def test_thesis_codeword(form):
	d, h = thesis_data(), thesis_pattern()
	config = CodeConfig(integer_code=EliasGamma(), canonical_form=form)
	bits = encode_compressed(compress(d, h, thesis_instances()), config)
	rebuilt = decode_compressed(bits, h, d.minimal_type(), d.alphabets, config)
	assert is_isomorphic(rebuilt, d)
	with pytest.raises(DecodeError, match="bits left"):
		decode_compressed(str(bits) + "0", h, d.minimal_type(), d.alphabets, config)


def test_lossy_codewords_are_the_compressed_graphs():
	d, h = thesis_data(), thesis_pattern()
	c = compress(d, h, thesis_instances(), "non-collapsing")
	from itgm.codes import GraphCode

	code = GraphCode(c.graph_type, c.graph.alphabets)
	assert encode_compressed(c) == code.encode(c.graph)

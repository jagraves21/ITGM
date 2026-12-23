"""Tests for src/itgm/compression/names.py."""

from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Dataset, LabelMap, LabelMaps
from itgm.compression import Mode, compress, compressed_label_maps
from tests.itgm.compression.helpers import (
	multi_labeled_example,
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import compression_cases

MAPS = LabelMaps(LabelMap("αβγ"), LabelMap("ω"), LabelMap("στω"))


def maps_for(mode, maps=MAPS):
	c = compress(thesis_data(), thesis_pattern(), thesis_instances(), mode)
	return compressed_label_maps(c.scheme, maps)


def test_lossy_and_attachments():
	for mode in ("collapsing", "non-collapsing", "lossless"):
		maps = maps_for(mode)
		assert maps.vertex.names == ("α", "β", "γ", "Λ")
		assert (maps.undirected, maps.directed) == (MAPS.undirected, MAPS.directed)


def test_ports():
	maps = maps_for("lossless-ports")
	assert maps.vertex.names == ("α", "β", "γ", "Λ", "bridge")
	assert maps.undirected.names == ("ω", "port:0", "port:1", "port:2", "port:3")
	assert maps.directed.names[3:] == (
		*(f"tail:{x}" for x in range(4)),
		*(f"head:{x}" for x in range(4)),
	)


def test_multi_labeled_ports():
	d, h, instances = multi_labeled_example()
	c = compress(d, h, instances, "lossless-ports")
	maps = compressed_label_maps(c.scheme, LabelMaps(vertex=LabelMap("abcd")))
	assert maps.undirected.names[-4:] == ("label:a", "label:b", "label:c", "label:d")
	assert maps.directed.names[-3:] == ("edge:0", "edge:1", "edge:2")


def test_without_names_and_with_taken_names():
	maps = maps_for("lossless", None)
	assert maps.vertex.names == ("0", "1", "2", "Λ")
	assert maps.undirected is None
	assert maps_for("lossless", LabelMaps(vertex=LabelMap("aΛb"))).vertex.names == (
		"a",
		"Λ",
		"b",
		"Λ'",
	)


@settings(deadline=None)
@given(compression_cases(), st.sampled_from(Mode))
def test_the_maps_fit_every_compressed_graph(case, mode):
	c = compress(*case, mode)
	Dataset(c.graph, compressed_label_maps(c.scheme))

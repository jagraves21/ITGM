// Tests for cpp/src/itgm/compression/header.cpp
#include <doctest/doctest.h>

#include "itgm/compression/header.hpp"
#include "itgm/compression/length.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;

TEST_CASE("nothing is sent when the type leaves nothing open") {
	const GraphType t = itgm_test::thesis_case().data.minimal_type();
	CHECK(header_length(t, false) == 0);
	CHECK(header_length(t, true) == 0);
}

TEST_CASE("the questions of the general type") {
	const GraphType t = GraphType::general();
	CHECK(header_length(t, false) == 5);
	CHECK(header_length(t, true) == 6);
	const Graph d(2, {Edge::directed({0}, {1}, {0})}, std::vector<IntSet>{{0, 1}, {0}},
	              Alphabets(2, 1, 1));
	const GraphType content = content_type(d, t);
	CHECK(content.directedness == Directedness::directed);
	CHECK(content.multi);
	CHECK_FALSE(content.loops);
	CHECK(content.vertex_labeling == Labeling::multi);
	CHECK(content.directed_labeling == Labeling::single);
	codes::BitWriter writer;
	encode_header(writer, t, content, true);
	CHECK(writer.bits().str() == "001001");
	codes::BitReader reader("001001");
	CHECK(decode_header(reader, t, true) == content);
	// Without ports, nobody asks whether all edges are directed.
	GraphType mixed = content;
	mixed.directedness = Directedness::mixed;
	codes::BitReader shorter("00100");
	CHECK(decode_header(shorter, t, false) == mixed);
}

TEST_CASE("declaring hyperedges costs one bit, parallel edges none") {
	const auto [d, h, instances] = itgm_test::thesis_case();
	for (Mode mode : {Mode::lossless, Mode::lossless_ports}) {
		LengthOptions options;
		options.mode = mode;
		options.graph_type = d.minimal_type();
		const auto base = compressed_length(d, h, instances, options);
		options.graph_type->hyper = true;
		CHECK(compressed_length(d, h, instances, options) == base + 1);
		options.graph_type->hyper = false;
		options.graph_type->multi = true;
		CHECK(compressed_length(d, h, instances, options) == base);
	}
}

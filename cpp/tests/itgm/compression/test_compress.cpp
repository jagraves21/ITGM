// Tests for cpp/src/itgm/compression/compress.cpp
#include <doctest/doctest.h>

#include "itgm/compression/compress.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::compression_error;
using itgm_test::contains_text;

TEST_CASE("compressed graphs match the shared vectors") {
	for (const auto& c : itgm_test::compression_cases()) {
		const auto example = itgm_test::case_of(c);
		const auto& d = example.data;
		const auto& h = example.pattern;
		const auto& instances = example.instances;
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("pattern").get<std::string>());
		for (Mode mode : modes) {
			CAPTURE(mode_name(mode));
			const auto& expected = c.at("modes").at(mode_name(mode));
			CompressOptions options;
			options.mode = mode;
			options.graph_type = itgm_test::type_of(c.at("graph_type"));
			const Compressed got = compress(d, h, instances, options);
			CHECK(got.graph == itgm_test::graph_from(expected.at("graph")));
			CHECK(got.graph_type == itgm_test::type_of(expected.at("graph_type")));
			CHECK(got.vertex_map == itgm_test::ints_from(expected.at("vertex_map")));
			CHECK(got.original_order ==
			      itgm_test::ints_from(expected.at("original_order")));
			CHECK(got.attachments.has_value() == (mode == Mode::lossless));
			options.check = false;
			CHECK(compress(d, h, instances, options).graph == got.graph);
		}
	}
}

TEST_CASE("without instances only the labels change") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const Compressed c = compress(d, h, {});
	CHECK(c.graph.num_vertices() == d.num_vertices());
	CHECK(c.decompress() == d);
}

TEST_CASE("bad arguments") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	CompressOptions options;
	options.graph_type = GraphType();
	CHECK(contains_text(compression_error([&] { compress(d, h, {}, options); }),
	                    "does not fit graph_type"));
	CHECK(contains_text(compression_error([&] {
		                    compress(d, h, {Instance({0, 1, 2, 3}, {1, 2, 3, 5})});
	                    }),
	                    "instance 0: "));
}

TEST_CASE("random compressed graphs fit their types") {
	std::mt19937 rng(2);
	for (int i = 0; i < 200; ++i) {
		const auto example = itgm_test::random_compression_case(rng, 10, 10);
		const auto& d = example.data;
		const auto& h = example.pattern;
		const auto& instances = example.instances;
		for (Mode mode : modes) {
			CompressOptions options;
			options.mode = mode;
			const Compressed c = compress(d, h, instances, options);
			c.graph.validate(c.graph_type);
			CHECK(c.graph.alphabets() == c.scheme.compressed_alphabets);
		}
	}
}

// Tests for cpp/src/itgm/compression/length.cpp
#include <doctest/doctest.h>

#include "itgm/compression/codeword.hpp"
#include "itgm/compression/length.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;

namespace {

void check_score(const Score& got, const itgm_test::json& expected) {
	CHECK(itgm_test::close(got.pattern, expected.at(0)));
	CHECK(itgm_test::close(got.data, expected.at(1)));
	CHECK(itgm_test::close(got.uncompressed, expected.at(2)));
}

} // namespace

TEST_CASE("scores match the shared vectors") {
	for (const auto& c : itgm_test::compression_cases()) {
		const auto [d, h, instances] = itgm_test::case_of(c);
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("pattern").get<std::string>());
		for (Mode mode : modes) {
			CAPTURE(mode_name(mode));
			const auto& expected = c.at("modes").at(mode_name(mode));
			LengthOptions options;
			options.mode = mode;
			options.graph_type = itgm_test::type_of(c.at("graph_type"));
			options.config = itgm_test::config_of(c.at("config"));
			const Score exact = mdl_score(d, h, instances, options);
			check_score(exact, expected.at("score"));
			check_score(theoretical_mdl_score(d, h, instances, options),
			            expected.at("theoretical"));
			const auto length = compressed_length(d, h, instances, options);
			CHECK(length == expected.at("bits").get<std::string>().size());
			CHECK(static_cast<double>(length) == exact.data);
			CHECK(itgm_test::close(
			    theoretical_compressed_length(d, h, instances, options),
			    expected.at("theoretical").at(1)));
			const auto [stats, t] = compressed_stats(d, h, instances, options);
			CHECK(stats ==
			      codes::GraphStats::of(itgm_test::graph_from(expected.at("graph"))));
			CHECK(t == itgm_test::type_of(expected.at("graph_type")));
		}
	}
}

TEST_CASE("a score's total and ratio") {
	const Score s{51, 83, 201};
	CHECK(s.total() == 134);
	CHECK(s.ratio() == doctest::Approx(134.0 / 201));
}

TEST_CASE("unchecked instances that overlap") {
	const auto [d, h, instances] = itgm_test::thesis_case();
	LengthOptions options;
	options.check = false;
	const std::vector<Instance> repeated(5, instances[0]);
	CHECK_THROWS_AS(compressed_length(d, h, repeated, options), CompressionError);
}

TEST_CASE("one instance in a much larger graph") {
	// Few instances are looked up in hash tables, and many in arrays.
	std::mt19937 rng(5);
	for (int i = 0; i < 40; ++i) {
		const auto [d, h, instances] = itgm_test::random_compression_case(rng, 8, 8);
		std::vector<Edge> edges = d.edges();
		std::vector<IntSet> labels = d.vertex_labels();
		const int n = d.num_vertices();
		for (int v = n; v < n + 3000; ++v) {
			labels.push_back(labels[0]);
		}
		const Graph large(n + 3000, edges, labels, d.alphabets());
		for (Mode mode : modes) {
			LengthOptions options;
			options.mode = mode;
			CHECK(compressed_stats(large, h, instances, options).first ==
			      codes::GraphStats::of(compress(large, h, instances, options).graph));
			std::vector<Instance> none;
			CHECK(compressed_stats(large, h, none, options).first ==
			      codes::GraphStats::of(compress(large, h, none, options).graph));
		}
	}
}

TEST_CASE("random lengths are those of the codewords") {
	std::mt19937 rng(4);
	for (int i = 0; i < 100; ++i) {
		const auto [d, h, instances] = itgm_test::random_compression_case(rng, 12, 14);
		for (Mode mode : modes) {
			LengthOptions options;
			options.mode = mode;
			CHECK(compressed_length(d, h, instances, options) ==
			      encode_compressed(compress(d, h, instances, options)).size());
		}
	}
}

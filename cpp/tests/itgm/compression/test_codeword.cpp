// Tests for cpp/src/itgm/compression/codeword.cpp
#include <doctest/doctest.h>

#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/codeword.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::contains_text;

TEST_CASE("codewords match the shared vectors, and the receiver rebuilds the data") {
	for (const auto& c : itgm_test::compression_cases()) {
		const auto example = itgm_test::case_of(c);
		const auto& d = example.data;
		const auto& h = example.pattern;
		const auto& instances = example.instances;
		const GraphType t = itgm_test::type_of(c.at("graph_type"));
		const codes::CodeConfig config = itgm_test::config_of(c.at("config"));
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("pattern").get<std::string>());
		for (Mode mode : modes) {
			CAPTURE(mode_name(mode));
			CompressOptions options;
			options.mode = mode;
			options.graph_type = t;
			const codes::Bits bits =
			    encode_compressed(compress(d, h, instances, options), config);
			CHECK(bits.str() ==
			      c.at("modes").at(mode_name(mode)).at("bits").get<std::string>());
			if (is_lossless(mode)) {
				CHECK(codes::is_isomorphic(
				    decode_compressed(bits, h, t, d.alphabets(), config, mode), d));
			}
		}
	}
}

TEST_CASE("bad codewords") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const auto& instances = example.instances;
	const std::string bits = encode_compressed(compress(d, h, instances)).str();
	const auto decode = [&](const std::string& word, Mode mode) {
		decode_compressed(codes::Bits(word), h, d.minimal_type(), d.alphabets(), {},
		                  mode);
	};
	CHECK_THROWS_WITH_AS(decode(bits + "0", Mode::lossless),
	                     doctest::Contains("bits left"), DecodeError);
	// Every shorter codeword is an error, not a crash.
	for (std::size_t n = 0; n < bits.size(); ++n) {
		CHECK_THROWS_AS(decode(bits.substr(0, n), Mode::lossless), Error);
	}
	CHECK(contains_text(
	    itgm_test::compression_error([&] { decode(bits, Mode::collapsing); }),
	    "lossy"));
}

TEST_CASE("damaged attachments give an error or a graph") {
	std::mt19937 rng(9);
	for (int i = 0; i < 40; ++i) {
		const auto example = itgm_test::random_compression_case(rng, 6, 8);
		const auto& d = example.data;
		const auto& h = example.pattern;
		const auto& instances = example.instances;
		const GraphType t = d.minimal_type();
		const Compressed c = compress(d, h, instances);
		const std::string bits = encode_compressed(c).str();
		const codes::GraphCode code(c.graph_type, c.graph.alphabets());
		// The attachments follow the compressed graph's codeword.
		for (std::size_t j = code.encode(c.graph).size(); j < bits.size(); ++j) {
			std::string word = bits;
			word[j] = word[j] == '0' ? '1' : '0';
			try {
				decode_compressed(codes::Bits(word), h, t, d.alphabets()).validate(t);
			} catch (const Error&) {
			}
		}
	}
}

// Tests for cpp/src/itgm/compression/decompress.cpp
#include <doctest/doctest.h>

#include "itgm/compression/decompress.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::compression_error;
using itgm_test::contains_text;

TEST_CASE("decompressing gives the data back") {
	std::mt19937 rng(3);
	std::vector<itgm_test::Case> cases;
	for (const auto& c : itgm_test::compression_cases()) {
		cases.push_back(itgm_test::case_of(c));
	}
	for (int i = 0; i < 300; ++i) {
		cases.push_back(itgm_test::random_compression_case(rng, 10, 12));
	}
	for (const auto& [d, h, instances] : cases) {
		for (Mode mode : {Mode::lossless, Mode::lossless_ports}) {
			CompressOptions options;
			options.mode = mode;
			const Compressed c = compress(d, h, instances, options);
			const Graph expected = itgm_test::reordered(d, c.original_order);
			CHECK(c.decompress() == expected);
			CHECK(decompress(c.graph, c.attachments, h, d.minimal_type(), d.alphabets(),
			                 c.scheme.content) == expected);
		}
	}
}

TEST_CASE("lossy results cannot be decompressed") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const auto& instances = example.instances;
	CompressOptions options;
	options.mode = Mode::collapsing;
	const Compressed c = compress(d, h, instances, options);
	CHECK(contains_text(compression_error([&] { c.decompress(); }), "lossy"));
}

TEST_CASE("malformed attachments") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const auto& instances = example.instances;
	const Compressed c = compress(d, h, instances);
	const auto error = [&](const Attachments& attachments) {
		return compression_error([&] {
			decompress(c.graph, attachments, h, d.minimal_type(), d.alphabets());
		});
	};
	const Attachments good = *c.attachments;
	CHECK(error(good) == "no error");
	Attachments bad = good;
	bad.ends.pop_back();
	CHECK(contains_text(error(bad), "attachments for"));
	std::size_t loop = 0;
	std::size_t arc = 0;
	for (std::size_t j = 0; j < c.graph.num_edges(); ++j) {
		(c.graph.edges()[j].is_directed() ? arc : loop) = j;
	}
	const auto with = [&](std::size_t j, std::vector<End> ends) {
		Attachments out = good;
		out.ends[j] = std::move(ends);
		return error(out);
	};
	CHECK(contains_text(with(loop, {{}}), "exactly its \xCE\x9B vertices"));
	CHECK(contains_text(with(loop, {{{3, {9}}}}), "bad pattern vertices"));
	CHECK(contains_text(with(loop, {{}, {}}), "one end"));
	CHECK(contains_text(with(arc, {{}}), "tail end and a head end"));
	bad = good;
	bad.extra[0] = {};
	CHECK(contains_text(error(bad), "not a \xCE\x9B"));
}

// Tests for cpp/src/itgm/compression/attachments.cpp
#include <doctest/doctest.h>

#include "itgm/compression/attachments.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;

namespace {

Attachments sent(const Compressed& c) {
	codes::BitWriter writer;
	encode_attachments(writer, c.graph, *c.attachments, c.scheme);
	codes::BitReader reader(writer.bits());
	return decode_attachments(reader, c.graph, c.scheme);
}

} // namespace

TEST_CASE("the thesis's attachments") {
	const auto [d, h, instances] = itgm_test::thesis_case();
	const Compressed c = compress(d, h, instances);
	REQUIRE(c.attachments);
	CHECK(c.attachments->extra.empty());
	REQUIRE(c.attachments->ends.size() == c.graph.num_edges());
	for (std::size_t j = 0; j < c.graph.num_edges(); ++j) {
		const Edge& e = c.graph.edges()[j];
		if (e == Edge::undirected({3}, {0})) {
			// The edge from a to d, inside the first instance.
			CHECK(c.attachments->ends[j] == std::vector<End>{{{3, {0, 3}}}});
		}
	}
	CHECK(sent(c) == *c.attachments);
}

TEST_CASE("extra labels") {
	GraphType t;
	t.vertex_labeling = t.undirected_labeling = Labeling::multi;
	const Alphabets a(5, 4, 0);
	const Graph h(2, {Edge::undirected({0, 1}, {0})}, std::vector<IntSet>{{0}, {1}}, a);
	const Graph d(3,
	              {Edge::undirected({0, 1}, {0, 2, 3}), Edge::undirected({1, 2}, {1})},
	              std::vector<IntSet>{{0, 3, 4}, {1}, {2}}, a);
	CompressOptions options;
	options.graph_type = t;
	const Compressed c = compress(d, h, {Instance({0, 1}, {0})}, options);
	const std::vector<IntSet> extra = {{3, 4}, {}, {2, 3}};
	CHECK(c.attachments->extra == std::map<int, std::vector<IntSet>>{{1, extra}});
	CHECK(sent(c) == *c.attachments);
}

TEST_CASE("renumbering") {
	const Attachments a{{{{}, {{5, {0}}}}}, {{5, {{1}}}}};
	const Attachments b{{{{}, {{0, {0}}}}}, {{0, {{1}}}}};
	CHECK(a.renumbered({5, 0, 1, 2, 3, 4}, {0}) == b);
	CHECK(a != b);
}

TEST_CASE("random attachments round trip") {
	std::mt19937 rng(1);
	for (int i = 0; i < 200; ++i) {
		const auto [d, h, instances] = itgm_test::random_compression_case(rng, 9, 9);
		const Compressed c = compress(d, h, instances);
		CHECK(sent(c) == *c.attachments);
	}
}

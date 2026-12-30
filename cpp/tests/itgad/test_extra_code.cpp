// Tests for cpp/src/itgad/extra_code.cpp. The codewords of the shared vectors are
// checked in test_anomalies.cpp.
#include <doctest/doctest.h>

#include "itgm/errors.hpp"

#include "itgad/extra_code.hpp"

using namespace itgad;
using itgm::Alphabets;
using itgm::Edge;
using itgm::Graph;
using itgm::codes::Bits;

namespace {

// A triangle in data with 4 vertex labels and 2 edge labels.
ExtraCode triangle_code() {
	const Graph norm(3,
	                 {Edge::undirected({0, 1}, {0}), Edge::undirected({0, 2}, {0}),
	                  Edge::undirected({1, 2}, {0})},
	                 std::vector<itgm::IntSet>{{0}, {1}, {2}}, Alphabets(4, 2, 0));
	return ExtraCode(norm, norm.minimal_type(), norm.alphabets());
}

} // namespace

TEST_CASE("an edge to a new vertex") {
	const ExtraCode code = triangle_code();
	Attachment a;
	a.inside = {{1, 0}};
	a.outside = {{0, {3}}};
	a.labels = {1};
	const Bits word = code.encode(a);
	CHECK(word.size() == 12);
	CHECK(code.length(a) == 12);
	CHECK(code.theoretical_length(a) < 12);
	CHECK(code.decode(word) == a);
}

TEST_CASE("bits that are not the codeword of an extra edge") {
	const ExtraCode code = triangle_code();
	CHECK_THROWS_WITH_AS(code.decode(Bits("10")),
	                     "this is not the codeword of an extra edge",
	                     itgm::DecodeError);
	// 4 vertices of a norm with 3.
	CHECK_THROWS_WITH_AS(code.decode(Bits("1101100")),
	                     "a set of 4, but there are only 3", itgm::DecodeError);
	CHECK_THROWS_AS(code.decode(Bits("11")), itgm::DecodeError);
	// All 3 vertices, no new one, label 0, and a bit too many.
	CHECK_THROWS_WITH_AS(code.decode(Bits("110101100")), "1 bits are left over",
	                     itgm::DecodeError);
}

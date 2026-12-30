// Tests for cpp/src/itgad/change_code.cpp. The codewords of the shared vectors are
// checked in test_anomalies.cpp.
#include <doctest/doctest.h>

#include "itgm/errors.hpp"

#include "itgad/change_code.hpp"
#include "itgad/errors.hpp"

using namespace itgad;
using itgm::Alphabets;
using itgm::Edge;
using itgm::Graph;
using itgm::codes::Bits;

namespace {

// A triangle labeled 0, 1, 2, in data with 4 vertex labels.
ChangeCode triangle_code() {
	const Graph norm(3,
	                 {Edge::undirected({0, 1}, {0}), Edge::undirected({0, 2}, {0}),
	                  Edge::undirected({1, 2}, {0})},
	                 std::vector<itgm::IntSet>{{0}, {1}, {2}}, Alphabets(4, 1, 0));
	return ChangeCode(norm, norm.minimal_type(), norm.alphabets());
}

} // namespace

TEST_CASE("a changed label") {
	const ChangeCode code = triangle_code();
	const std::vector<Change> changes = {{ChangeKind::vertex_label, 1, 1, 3}};
	CHECK(code.encode(changes).str() == "1010000110");
	CHECK(code.length(changes) == 10);
	CHECK(code.decode(Bits("1010000110")) == changes);
}

TEST_CASE("changes that are not of this norm") {
	const ChangeCode code = triangle_code();
	CHECK_THROWS_AS(code.length({{ChangeKind::missing_edge, 3}}), AnomalyError);
	CHECK_THROWS_AS(code.length({{ChangeKind::vertex_label, 0, 1, 2}}), AnomalyError);
	CHECK_THROWS_AS(code.length({{ChangeKind::vertex_label, 0, 0}}), AnomalyError);
	CHECK_THROWS_AS(code.length({{ChangeKind::vertex_label, 0, 0, 0}}), AnomalyError);
}

TEST_CASE("bits that are not a codeword") {
	const ChangeCode code = triangle_code();
	CHECK_THROWS_WITH_AS(code.decode(Bits("110")), "1 bits are left over",
	                     itgm::DecodeError);
	// 4 missing edges of 3.
	CHECK_THROWS_WITH_AS(code.decode(Bits("01101")),
	                     "4 changes, but there are only 3 places", itgm::DecodeError);
	// An edge label changed, but the alphabet has only one.
	CHECK_THROWS_WITH_AS(code.decode(Bits("10100101")),
	                     "a label changed, but there is no other", itgm::DecodeError);
	CHECK_THROWS_AS(code.decode(Bits("10")), itgm::DecodeError);
}

// Tests for cpp/src/itgad/extra.cpp. The searches themselves are checked in
// test_anomalies.cpp.
#include <doctest/doctest.h>

#include <algorithm>
#include <utility>
#include <vector>

#include "itgm/compression/find.hpp"

#include "compression_support.hpp"
#include "itgad/extra.hpp"

using namespace itgad;
using itgm::Edge;
using itgm::Graph;
using itgm_test::undirected;

TEST_CASE("an extra edge is reported once, the way that most of them look") {
	// Two triangles, each with an edge to a new vertex, and an edge between the two.
	const Graph norm = undirected(3, {{0, 1}, {0, 2}, {1, 2}});
	const Graph data = undirected(
	    8, {{0, 1}, {0, 2}, {1, 2}, {3, 4}, {3, 5}, {4, 5}, {2, 6}, {5, 7}, {0, 3}});
	const auto found =
	    extra_edges(data, norm, itgm::compression::find_instances(data, norm));
	REQUIRE(found.size() == 3);
	std::vector<int> extras;
	for (const ExtraEdge& x : found) {
		extras.push_back(x.extra);
		CHECK(x.frequency == 3);
	}
	std::sort(extras.begin(), extras.end());
	CHECK(extras == std::vector<int>{6, 7, 8});
}

TEST_CASE("how a directed edge is attached") {
	const Graph data(4, {Edge::directed({0}, {1}), Edge::directed({1, 3}, {2})});
	const Attachment a = attachment_of(data, {1, 0}, 1);
	CHECK(a.directed);
	CHECK(a.inside == std::vector<std::pair<int, int>>{{0, 1}});
	CHECK(a.outside == std::vector<std::pair<int, itgm::IntSet>>{{1, {}}, {2, {}}});
}

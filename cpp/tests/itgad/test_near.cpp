// Tests for cpp/src/itgad/near.cpp. The searches themselves are checked in
// test_anomalies.cpp.
#include <doctest/doctest.h>

#include <algorithm>

#include "itgm/errors.hpp"

#include "compression_support.hpp"
#include "itgad/errors.hpp"
#include "itgad/near.hpp"

using itgad::near_matches;
using itgm::Graph;
using itgm_test::undirected;

TEST_CASE("a triangle with an open side is a near match") {
	const Graph norm = undirected(3, {{0, 1}, {0, 2}, {1, 2}});
	const Graph data = undirected(6, {{0, 1}, {0, 2}, {1, 2}, {3, 4}, {4, 5}});
	const auto found = near_matches(data, norm);
	CHECK(found.num_instances == 1);
	CHECK(found.num_covered == 3);
	REQUIRE(found.matches.size() == 1);
	CHECK(found.matches[0].group == 0);
	CHECK(std::count(found.matches[0].edges.begin(), found.matches[0].edges.end(),
	                 -1) == 1);
}

TEST_CASE("a norm that cannot be used is an error") {
	const Graph data = undirected(3, {{0, 1}, {1, 2}});
	CHECK_THROWS_WITH_AS(near_matches(data, Graph(1)), "the norm must have an edge",
	                     itgad::AnomalyError);
	CHECK_THROWS_WITH_AS(near_matches(data, undirected(3, {{0, 1}})),
	                     "the norm must be connected", itgad::AnomalyError);
	CHECK_THROWS_WITH_AS(near_matches(data, undirected(2, {{0, 1}}), 0),
	                     "max_changes must be an int >= 1, got 0", itgad::AnomalyError);
	CHECK_THROWS_AS(near_matches(data, undirected(3, {{0, 1, 2}})),
	                itgm::CompressionError);
}

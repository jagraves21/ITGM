// Tests for cpp/src/itgad/near.cpp. The searches themselves are checked in
// test_anomalies.cpp.
#include <doctest/doctest.h>

#include <algorithm>

#include "itgm/compression/find.hpp"
#include "itgm/errors.hpp"

#include "compression_support.hpp"
#include "itgad/errors.hpp"
#include "itgad/near.hpp"

using itgm::Graph;
using itgm_test::undirected;

namespace {

std::vector<itgad::NearMatch> near_matches(const Graph& data, const Graph& norm) {
	return itgad::near_matches(data, norm,
	                           itgm::compression::find_instances(data, norm));
}

} // namespace

TEST_CASE("a triangle with an open side is a near match") {
	const Graph norm = undirected(3, {{0, 1}, {0, 2}, {1, 2}});
	const Graph data = undirected(6, {{0, 1}, {0, 2}, {1, 2}, {3, 4}, {4, 5}});
	const auto found = near_matches(data, norm);
	REQUIRE(found.size() == 1);
	CHECK(found[0].group == 0);
	CHECK(std::count(found[0].edges.begin(), found[0].edges.end(), -1) == 1);
}

TEST_CASE("how much of the data the norm covers") {
	const Graph path = undirected(3, {{0, 1}, {1, 2}});
	const Graph triangle = undirected(4, {{0, 1}, {0, 2}, {1, 2}});
	const auto coverage =
	    itgad::coverage_of(itgm::compression::find_instances(triangle, path));
	CHECK(coverage.places == 1);
	CHECK(coverage.vertices == std::vector<int>{0, 1, 2});
}

TEST_CASE("a norm that cannot be used is an error") {
	const Graph data = undirected(3, {{0, 1}, {1, 2}});
	CHECK_THROWS_WITH_AS(itgad::check_norm(data, Graph(1)),
	                     "the norm must have an edge", itgad::AnomalyError);
	CHECK_THROWS_WITH_AS(itgad::check_norm(data, undirected(3, {{0, 1}})),
	                     "the norm must be connected", itgad::AnomalyError);
	CHECK_THROWS_WITH_AS(itgad::check_norm(data, undirected(2, {{0, 1}}), 0),
	                     "max_changes must be an int >= 1, got 0", itgad::AnomalyError);
	CHECK_THROWS_AS(itgad::check_norm(data, undirected(3, {{0, 1, 2}})),
	                itgm::CompressionError);
}

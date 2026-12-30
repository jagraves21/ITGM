// Tests for cpp/src/itgad/changes.cpp
#include <doctest/doctest.h>

#include <limits>
#include <string>

#include "itgad/changes.hpp"
#include "itgad/errors.hpp"

using namespace itgad;

TEST_CASE("the cost of changes") {
	const std::vector<Change> changes = {{ChangeKind::vertex_label, 0, 1, 2},
	                                     {ChangeKind::edge_label, 0, 1},
	                                     {ChangeKind::missing_vertex, 1},
	                                     {ChangeKind::missing_edge, 1},
	                                     {ChangeKind::missing_edge, 2}};
	CHECK(Costs{}.of(changes) == 5);
	CHECK(Costs{1, 10, 100, 1000}.of(changes) == 2111);
	CHECK(Costs{}.of({}) == 0);
}

TEST_CASE("a cost must be above 0") {
	Costs{0.1, 1, 1, 1}.check();
	CHECK_THROWS_WITH_AS((Costs{1, 0, 1, 1}.check()),
	                     "the cost edge_label must be a number above 0, got 0",
	                     AnomalyError);
	CHECK_THROWS_AS((Costs{1, 1, -1, 1}.check()), AnomalyError);
	CHECK_THROWS_AS((Costs{1, 1, 1, std::numeric_limits<double>::infinity()}.check()),
	                AnomalyError);
	CHECK_THROWS_AS((Costs{std::numeric_limits<double>::quiet_NaN(), 1, 1, 1}.check()),
	                AnomalyError);
}

TEST_CASE("the names of the kinds") {
	CHECK(change_kind_name(ChangeKind::vertex_label) == std::string("vertex-label"));
	CHECK(change_kind_name(ChangeKind::edge_label) == std::string("edge-label"));
	CHECK(change_kind_name(ChangeKind::missing_vertex) ==
	      std::string("missing-vertex"));
	CHECK(change_kind_name(ChangeKind::missing_edge) == std::string("missing-edge"));
}

// Tests for cpp/src/itgm/mining/result.cpp
#include <doctest/doctest.h>

#include "itgm/mining/result.hpp"

using namespace itgm::mining;

TEST_CASE("the extension graph's neighbors") {
	const ExtensionGraph g{{}, {{0, 2}, {0, 3}, {1, 3}, {3, 4}}};
	CHECK(g.children(0) == std::vector<int>{2, 3});
	CHECK(g.children(3) == std::vector<int>{4});
	CHECK(g.children(4).empty());
	CHECK(g.parents(3) == std::vector<int>{0, 1});
	CHECK(g.parents(0).empty());
}

TEST_CASE("a pattern's score") {
	MinedPattern p;
	p.pattern_length = 10;
	p.data_length = 25;
	p.uncompressed = 40;
	CHECK(p.mdl() == 35);
	CHECK(p.bits_saved() == 5);
}

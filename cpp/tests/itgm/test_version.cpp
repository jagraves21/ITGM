// Tests for cpp/src/itgm/version.cpp
#include <doctest/doctest.h>

#include <fstream>
#include <string>

#include "itgm/version.hpp"

TEST_CASE("version() matches the top-level VERSION file") {
	std::ifstream in(ITGM_REPO_ROOT "/VERSION");
	REQUIRE(in.good());
	std::string expected;
	in >> expected;
	CHECK(itgm::version() == expected);
}

TEST_CASE("version() looks like MAJOR.MINOR.PATCH") {
	const std::string v = itgm::version();
	int dots = 0;
	for (char c : v) {
		if (c == '.') {
			++dots;
		} else {
			CHECK(c >= '0');
			CHECK(c <= '9');
		}
	}
	CHECK(dots == 2);
}

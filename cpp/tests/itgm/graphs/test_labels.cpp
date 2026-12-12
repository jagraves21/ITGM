// Tests for cpp/src/itgm/graphs/labels.cpp
#include <doctest/doctest.h>

#include "itgm/errors.hpp"
#include "itgm/graphs/labels.hpp"

using namespace itgm;

TEST_CASE("parts are named like the Python Part values") {
	CHECK(std::string(part_name(Part::vertex)) == "vertex");
	CHECK(std::string(part_name(Part::undirected)) == "undirected");
	CHECK(std::string(part_name(Part::directed)) == "directed");
}

TEST_CASE("alphabets") {
	Alphabets a(1, 2, 3);
	CHECK(a.size(Part::vertex) == 1);
	CHECK(a.size(Part::undirected) == 2);
	CHECK(a.size(Part::directed) == 3);
	CHECK(a.repr() == "Alphabets(vertex=1, undirected=2, directed=3)");
	CHECK(a.extend(Part::undirected, 5) == Alphabets(1, 7, 3));
	CHECK(a.extend(Part::directed, 0) == a);
	CHECK(Alphabets() == Alphabets(0, 0, 0));
	CHECK_THROWS_AS(Alphabets(-1, 0, 0), GraphError);
}

TEST_CASE("label maps") {
	LabelMap m({"red", "green"});
	CHECK(m.size() == 2);
	CHECK(m.name(1) == "green");
	CHECK(m.index("red") == 0);
	CHECK(m.contains("green"));
	CHECK_FALSE(m.contains("blue"));
	CHECK_THROWS_AS(m.extend({"green"}), GraphError);
	LabelMap e = m.extend({"blue"});
	CHECK(e.names() == std::vector<std::string>{"red", "green", "blue"});
	CHECK_THROWS_AS(LabelMap({"a", "a"}), GraphError);

	LabelMaps maps;
	CHECK_FALSE(maps.any());
	CHECK(maps.get(Part::vertex) == nullptr);
	maps.set(Part::directed, m);
	CHECK(maps.any());
	REQUIRE(maps.get(Part::directed) != nullptr);
	CHECK(*maps.get(Part::directed) == m);
	maps.set(Part::directed, std::nullopt);
	CHECK_FALSE(maps.any());
}

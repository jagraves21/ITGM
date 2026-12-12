// Tests for cpp/src/itgm/io/label_maps.cpp
#include <doctest/doctest.h>

#include <sstream>

#include "io_support.hpp"

using namespace itgm;

TEST_CASE("bad label files raise the errors in the shared vectors") {
	itgm_test::check_reader("labels");
}

TEST_CASE("label maps round-trip") {
	LabelMaps maps;
	maps.set(Part::undirected, LabelMap({"single", "double", "with space"}));
	maps.set(Part::directed, LabelMap({"x"}));
	std::stringstream text(io::format_label_maps(maps));
	CHECK(io::read_label_maps(text) == maps);
}

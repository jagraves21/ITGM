// Tests for cpp/src/itgm/io/native.cpp
#include <doctest/doctest.h>

#include <cstdio>
#include <sstream>

#include "io_support.hpp"

using namespace itgm;

TEST_CASE("itgm files match the shared vectors") {
	itgm_test::check_reader("itgm");
}

TEST_CASE("writing and reading back a dataset with label names") {
	LabelMaps maps;
	maps.set(Part::vertex, LabelMap({"C", "O"}));
	Dataset d(
	    std::vector<Graph>{Graph(2, {Edge::undirected({0, 1})},
		                         std::vector<IntSet>{{0}, {1}}, Alphabets(2, 0, 0)),
		                   Graph(1, {}, std::vector<IntSet>{{1}}, Alphabets(2, 0, 0))},
	    maps);
	const std::string path = "itgm_test_native.itgm";
	const std::string labels = "itgm_test_native.labels";
	io::write_dataset(d, path, labels);
	CHECK(io::read_dataset(path, labels) == d);
	std::stringstream text;
	io::write_dataset(d, text);
	CHECK(io::read_dataset(text).graphs() == d.graphs());
	std::remove(path.c_str());
	std::remove(labels.c_str());
}

TEST_CASE("a missing file raises a file error") {
	CHECK_THROWS_AS(io::read_dataset("no/such/file.itgm"), FileError);
	try {
		io::read_dataset("no/such/file.itgm");
	} catch (const FileError& e) {
		CHECK(e.filename() == "no/such/file.itgm");
	}
}

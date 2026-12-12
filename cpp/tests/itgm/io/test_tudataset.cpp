// Tests for cpp/src/itgm/io/tudataset.cpp
#include <doctest/doctest.h>

#include "io_support.hpp"

TEST_CASE("TU datasets match the shared vectors") {
	itgm_test::check_reader("tu");
}

TEST_CASE("a folder without the files raises a file error") {
	CHECK_THROWS_AS(
	    itgm::io::read_tudataset(itgm_test::repo_path("tests/vectors/io/inputs")),
	    itgm::FileError);
}

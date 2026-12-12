// Tests for cpp/src/itgm/io/subdue.cpp
#include <doctest/doctest.h>

#include "io_support.hpp"

TEST_CASE("subdue files match the shared vectors") {
	itgm_test::check_reader("subdue");
}

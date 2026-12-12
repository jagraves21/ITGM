// Tests for cpp/src/itgm/io/edgelist.cpp
#include <doctest/doctest.h>

#include "io_support.hpp"

TEST_CASE("edgelist files match the shared vectors") {
	itgm_test::check_reader("edgelist");
}

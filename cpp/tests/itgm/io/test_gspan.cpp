// Tests for cpp/src/itgm/io/gspan.cpp
#include <doctest/doctest.h>

#include "io_support.hpp"

TEST_CASE("gspan files match the shared vectors") {
	itgm_test::check_reader("gspan");
}

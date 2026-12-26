// Tests for cpp/src/itgm/detail/text.cpp
#include <doctest/doctest.h>

#include <cmath>
#include <ostream>
#include <string>
#include <vector>

#include "itgm/detail/text.hpp"

using namespace itgm::detail;

TEST_CASE("py_repr quotes like Python repr") {
	CHECK(py_repr("abc") == "'abc'");
	CHECK(py_repr("it's") == "\"it's\"");
	CHECK(py_repr("a\"b'c") == "'a\"b\\'c'");
	CHECK(py_repr("tab\there") == "'tab\\there'");
	CHECK(py_repr("new\nline") == "'new\\nline'");
	CHECK(py_repr("back\\slash") == "'back\\\\slash'");
	CHECK(py_repr("") == "''");
}

TEST_CASE("set_repr prints a Python set") {
	CHECK(set_repr({}) == "set()");
	CHECK(set_repr({3}) == "{3}");
	CHECK(set_repr({0, 1, 2}) == "{0, 1, 2}");
}

TEST_CASE("joining, splitting and stripping") {
	CHECK(join({"a", "b", "c"}, ", ") == "a, b, c");
	CHECK(join({}, ",") == "");
	CHECK(join_ints({1, 2, 3}, " ") == "1 2 3");
	CHECK(split_ws("  a\tb  c \r\n") == std::vector<std::string>{"a", "b", "c"});
	CHECK(split_ws("   ").empty());
	CHECK(strip("  x y \t") == "x y");
	CHECK(strip("") == "");
	CHECK(is_digits("0123"));
	CHECK_FALSE(is_digits(""));
	CHECK_FALSE(is_digits("-1"));
	CHECK(is_space(' '));
	CHECK_FALSE(is_space('x'));
	CHECK(replace_all("a-b-c", "-", "--") == "a--b--c");
}

TEST_CASE("format_fixed rounds like Python's format") {
	CHECK(format_fixed(39.84063, 2) == "39.84");
	CHECK(format_fixed(2.0, 3) == "2.000");
	CHECK(format_fixed(0.125, 2) == "0.12");
	CHECK(format_fixed(1234567.891, 0) == "1234568");
}

TEST_CASE("float_repr writes the fewest digits, as Python's repr") {
	CHECK(float_repr(0.0) == "0.0");
	CHECK(float_repr(201.0) == "201.0");
	CHECK(float_repr(0.1) == "0.1");
	CHECK(float_repr(0.1 + 0.2) == "0.30000000000000004");
	CHECK(float_repr(-1.5) == "-1.5");
	CHECK(float_repr(190.49378041850332) == "190.49378041850332");
	CHECK(float_repr(0.0001) == "0.0001");
	CHECK(float_repr(0.00001) == "1e-05");
	CHECK(float_repr(-2.5e-7) == "-2.5e-07");
	CHECK(float_repr(1234567890123456.0) == "1234567890123456.0");
	CHECK(float_repr(1e16) == "1e+16");
	CHECK(float_repr(1.7976931348623157e308) == "1.7976931348623157e+308");
	CHECK(float_repr(HUGE_VAL) == "inf");
	CHECK(float_repr(-HUGE_VAL) == "-inf");
	CHECK(float_repr(std::nan("")) == "nan");
}

TEST_CASE("numbers as text") {
	CHECK(hex(0) == "0000000000000000");
	CHECK(hex(0x9dd3c45120c6be94U) == "9dd3c45120c6be94");
	CHECK(with_commas(0) == "0");
	CHECK(with_commas(999) == "999");
	CHECK(with_commas(1000) == "1,000");
	CHECK(with_commas(5000000001) == "5,000,000,001");
}

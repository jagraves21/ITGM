// Tests for cpp/src/itgm/detail/text.cpp
#include <doctest/doctest.h>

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

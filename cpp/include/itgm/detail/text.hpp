// itgm/detail/text.hpp -- string helpers shared by the library (not public API).
//
// Error messages follow the Python implementation word for word, including
// Python's repr() of strings and sets, so that both give the same messages.
#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace itgm::detail {

// Python's repr() of a str: 'text', with quotes and escapes as Python writes them.
std::string py_repr(std::string_view text);

// Python's repr() of a set of ints: {1, 2, 3}, or set() when empty.
std::string set_repr(const std::vector<int>& items);

// The items joined by sep.
std::string join(const std::vector<std::string>& items, std::string_view sep);

// The ints joined by sep.
std::string join_ints(const std::vector<int>& items, std::string_view sep);

// Python's str.split(): split on runs of whitespace, dropping empty pieces.
std::vector<std::string> split_ws(std::string_view text);

// Python's str.strip().
std::string_view strip(std::string_view text);

// Whether c is whitespace in Python's sense (ASCII only).
bool is_space(char c);

// Whether text is a non-empty run of ASCII digits.
bool is_digits(std::string_view text);

// Replaces every occurrence of from in text with to.
std::string replace_all(std::string text, std::string_view from, std::string_view to);

// Formats x with a fixed number of decimal places, as Python's f"{x:.{p}f}".
std::string format_fixed(double x, int places);

// Python's repr() of a float: the fewest digits that give x back.
std::string float_repr(double x);

// The 16 hexadecimal digits of a number.
std::string hex(std::uint64_t value);

// 1000000 as "1,000,000".
std::string with_commas(std::uint64_t value);

} // namespace itgm::detail

// Shared by mine and results: the table of patterns.
#pragma once

#include <string>
#include <vector>

#include "itgm/mining/result.hpp"

namespace itgm::cli {

// A table of patterns and their scores. Theoretical lengths are printed with precision
// decimal places. ranks numbers the patterns from 1. For a collection, the table says
// how many graphs have each pattern.
std::vector<std::string>
pattern_table(const std::vector<mining::MinedPattern>& patterns, bool theoretical,
              int precision, bool ranks = false, bool collection = false);

// Parses a number of bytes such as 500MB for --max-disk; the result is only digits.
std::string size_in_bytes(const std::string& text);

} // namespace itgm::cli

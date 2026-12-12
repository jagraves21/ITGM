// itgm/codes/matrix.hpp -- the sparse (0,1)-matrix code Gamma and its count codes.
//
// A matrix is given by its size m x n and the set of positions of its 1s,
// numbered row by row (the 1 in row r and column c is position r * n + c).
// Gamma_{m,n} sends the number of 1s, k, as a positive integer chosen by a count
// code and written with an integer code, then the lexicographic rank of the set
// of positions among all C(mn, k) such sets. When m or n is 0 it sends nothing.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "itgm/codes/bits.hpp"
#include "itgm/codes/integers.hpp"

namespace itgm::codes {

// Maps k, the number of 1s in an m x n matrix, to the positive integer sent.
enum class CountCode {
	k_minus_n_plus_1, // k - n + 1; needs a 1 in every column (the default)
	k,                // k; needs k >= 1
	k_plus_1,         // k + 1; any k >= 0
};

// All count codes, the default first, for tests and tools.
inline constexpr CountCode count_codes[] = {CountCode::k_minus_n_plus_1, CountCode::k,
                                            CountCode::k_plus_1};

// "k-n+1", "k" or "k+1".
const char* count_code_name(CountCode code);
// The code named name; throws CodeError for an unknown name.
CountCode count_code_from_name(const std::string& name);

// The positive integer that is sent for k, and its inverse.
std::uint64_t count_value(CountCode code, std::uint64_t k, std::uint64_t m,
                          std::uint64_t n);
std::uint64_t count_from_value(CountCode code, std::uint64_t value, std::uint64_t m,
                               std::uint64_t n);

// The length of Gamma_{m,n} for a matrix with k ones (it depends only on k).
std::uint64_t matrix_length(std::uint64_t m, std::uint64_t n, std::uint64_t k,
                            CountCode count_code,
                            IntegerCode integer_code = IntegerCode::delta);
double matrix_theoretical_length(std::uint64_t m, std::uint64_t n, std::uint64_t k,
                                 CountCode count_code,
                                 IntegerCode integer_code = IntegerCode::delta);
// Writes Gamma_{m,n} of the matrix whose 1s are at positions.
void matrix_encode(BitWriter& writer, std::vector<std::uint64_t> positions,
                   std::uint64_t m, std::uint64_t n, CountCode count_code,
                   IntegerCode integer_code = IntegerCode::delta);
// Reads Gamma_{m,n}; returns the sorted positions of the 1s.
std::vector<std::uint64_t> matrix_decode(BitReader& reader, std::uint64_t m,
                                         std::uint64_t n, CountCode count_code,
                                         IntegerCode integer_code = IntegerCode::delta);

// Gamma with dimensions (Chapter 3): m, n, then Gamma_{m,n}.
std::uint64_t sized_matrix_length(std::uint64_t m, std::uint64_t n, std::uint64_t k,
                                  CountCode count_code,
                                  IntegerCode integer_code = IntegerCode::delta);
void sized_matrix_encode(BitWriter& writer, std::vector<std::uint64_t> positions,
                         std::uint64_t m, std::uint64_t n, CountCode count_code,
                         IntegerCode integer_code = IntegerCode::delta);
struct SizedMatrix {
	std::uint64_t m;
	std::uint64_t n;
	std::vector<std::uint64_t> positions;
};
SizedMatrix sized_matrix_decode(BitReader& reader, CountCode count_code,
                                IntegerCode integer_code = IntegerCode::delta);

} // namespace itgm::codes

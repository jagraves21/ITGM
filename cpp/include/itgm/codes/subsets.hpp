// itgm/codes/subsets.hpp -- binomials, k-subset ranking, and codes for subsets.
//
// Subsets of 0 .. n-1 are ranked in lexicographic order of their sorted
// elements, as in the thesis's Chapter 3 ({2, 3, 5, 7} among the 4-subsets of
// 1 .. 10 has rank 91). In terms of indicator bit strings this order puts 1
// before 0, so {0, .., k-1} has rank 0.
#pragma once

#include <cstdint>
#include <vector>

#include "itgm/bigint.hpp"
#include "itgm/codes/bits.hpp"

namespace itgm::codes {

// The exact binomial coefficient C(n, k) (0 when k > n).
BigUint binomial(std::uint64_t n, std::uint64_t k);
// lg C(n, k), for 0 <= k <= n.
double lg_binomial(std::uint64_t n, std::uint64_t k);
// ceil(lg C(n, k)), exact, for 0 <= k <= n. Large cases use a float and build
// the exact binomial only when the float is too close to an integer.
std::uint64_t ceil_lg_binomial(std::uint64_t n, std::uint64_t k);

// The lexicographic rank of a subset of 0 .. n-1 among subsets of its size.
// The subset need not be sorted; throws CodeError for repeats or elements
// outside 0 .. n-1.
BigUint rank_subset(std::vector<std::uint64_t> subset, std::uint64_t n);
// The k-subset of 0 .. n-1 with lexicographic rank rank, sorted.
std::vector<std::uint64_t> unrank_subset(const BigUint& rank, std::uint64_t n,
                                         std::uint64_t k);

// The fixed-length subset code U_[S]^k: the rank in ceil(lg C(n, k)) bits.
std::uint64_t subset_length(std::uint64_t n, std::uint64_t k);
double subset_theoretical_length(std::uint64_t n, std::uint64_t k);
void subset_encode(BitWriter& writer, std::vector<std::uint64_t> subset,
                   std::uint64_t n);
std::vector<std::uint64_t> subset_decode(BitReader& reader, std::uint64_t n,
                                         std::uint64_t k);

// The quasi-uniform finite-subset code of Chapter 3 (with the errata): gamma(m +
// 1) with m = ceil(lg(max + 1)), gamma(k), then the rank among the k-subsets of
// 0 .. 2^m - 1.
std::uint64_t quasi_uniform_subset_length(std::vector<std::uint64_t> subset);
void quasi_uniform_subset_encode(BitWriter& writer, std::vector<std::uint64_t> subset);
std::vector<std::uint64_t> quasi_uniform_subset_decode(BitReader& reader);

// Sorts subset and checks it is a set of elements of 0 .. n-1.
std::vector<std::uint64_t> sorted_subset(std::vector<std::uint64_t> subset,
                                         std::uint64_t n);

} // namespace itgm::codes

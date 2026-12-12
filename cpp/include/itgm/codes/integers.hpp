// itgm/codes/integers.hpp -- codes for integers: Elias gamma, delta and omega,
// the fixed-length code U_n, and the quasi-uniform integer code of the thesis's
// Chapter 3.
//
// Every code has an *_encode(writer, ...), a *_decode(reader, ...) and a
// *_length(...) function. Theoretical lengths replace a uniform code's
// ceil(lg n) with lg n; Elias code lengths are always integers.
//
// The graph codes send their integers with a configurable IntegerCode: gamma,
// delta (the default) or omega.
#pragma once

#include <cstdint>
#include <string>

#include "itgm/codes/bits.hpp"

namespace itgm::codes {

// ceil(lg n) for n >= 1.
std::uint64_t ceil_lg(std::uint64_t n);
// floor(lg n) + 1 for n >= 1, and 0 for 0 (Python's int.bit_length()).
std::uint64_t bit_length(std::uint64_t n);

std::uint64_t gamma_length(std::uint64_t n);
void gamma_encode(BitWriter& writer, std::uint64_t n);
std::uint64_t gamma_decode(BitReader& reader);

std::uint64_t delta_length(std::uint64_t n);
void delta_encode(BitWriter& writer, std::uint64_t n);
std::uint64_t delta_decode(BitReader& reader);

std::uint64_t omega_length(std::uint64_t n);
void omega_encode(BitWriter& writer, std::uint64_t n);
std::uint64_t omega_decode(BitReader& reader);

// A prefix-free code for the integers n >= 1.
enum class IntegerCode { delta, gamma, omega };

// All integer codes, the default first, for tests and tools.
inline constexpr IntegerCode integer_codes[] = {IntegerCode::delta, IntegerCode::gamma,
                                                IntegerCode::omega};

// "delta", "gamma" or "omega".
const char* integer_code_name(IntegerCode code);
// The code named name; throws CodeError for an unknown name.
IntegerCode integer_code_from_name(const std::string& name);

void integer_encode(IntegerCode code, BitWriter& writer, std::uint64_t n);
std::uint64_t integer_decode(IntegerCode code, BitReader& reader);
std::uint64_t integer_length(IntegerCode code, std::uint64_t n);

// U_n, the fixed-length code on 0 .. n-1 (0 bits when n = 1).
std::uint64_t uniform_length(std::uint64_t n);
double uniform_theoretical_length(std::uint64_t n);
void uniform_encode(BitWriter& writer, std::uint64_t value, std::uint64_t n);
std::uint64_t uniform_decode(BitReader& reader, std::uint64_t n);

// gamma(m + 1) with m = ceil(lg n), then n - 1 in m bits (Chapter 3).
std::uint64_t quasi_uniform_length(std::uint64_t n);
void quasi_uniform_encode(BitWriter& writer, std::uint64_t n);
std::uint64_t quasi_uniform_decode(BitReader& reader);

} // namespace itgm::codes

// itgm/bigint.hpp -- a small unsigned big integer.
//
// Python's codes use unbounded ints for subset ranks and binomials C(n, k). This
// is the C++ counterpart: only the operations those codes need (addition,
// subtraction, comparison, multiplication and division by a machine word, bit
// length, and reading and writing a fixed number of bits), plus multiplication of
// two big numbers (Karatsuba) and exact division by a big number (Hensel), which
// let the subset codes jump over long runs of binomial steps at once.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace itgm {

class BigUint {
public:
	BigUint() = default;
	BigUint(std::uint64_t value); // NOLINT(google-explicit-constructor)

	// Parses a string of '0' and '1' characters (most significant first).
	static BigUint from_binary(const std::string& bits);
	// Parses a decimal number.
	static BigUint from_decimal(const std::string& text);

	bool is_zero() const {
		return limbs_.empty();
	}
	// The number of bits in the binary form (0 for zero), as Python's bit_length().
	std::uint64_t bit_length() const;
	// Whether the value fits in 64 bits, and the value if so.
	bool fits_u64() const {
		return limbs_.size() <= 1;
	}
	std::uint64_t to_u64() const;
	// The value as a double (rounded toward zero beyond 64 significant bits).
	double to_double() const;
	// lg of the value, for a value >= 1.
	double log2() const;

	// The value in binary, padded with zeros to width bits. Throws CodeError if
	// it does not fit.
	std::string to_binary(std::uint64_t width) const;
	std::string to_decimal() const;

	BigUint& operator+=(const BigUint& other);
	// Throws CodeError if other is larger.
	BigUint& operator-=(const BigUint& other);
	BigUint& operator*=(std::uint64_t factor);
	// Exact division is not checked; the remainder is dropped. divisor must be
	// below 2^63.
	BigUint& operator/=(std::uint64_t divisor);
	// Divides in place and returns the remainder.
	std::uint64_t divmod(std::uint64_t divisor);
	// *this = *this * factor / divisor, where the quotient is known to be exact
	// (as when stepping a binomial coefficient). One pass, no hardware division,
	// when both fit in 32 bits. Throws CodeError for a zero divisor.
	BigUint& mul_div_exact(std::uint64_t factor, std::uint64_t divisor);
	// The same with big numbers: *this = *this * factor / divisor, exact.
	BigUint& mul_div_exact(const BigUint& factor, const BigUint& divisor);
	BigUint& operator>>=(std::uint64_t bits);

	// The product lo * (lo + 1) * ... * (hi - 1); 1 when lo >= hi.
	static BigUint product_range(std::uint64_t lo, std::uint64_t hi);
	friend BigUint operator*(const BigUint& a, const BigUint& b);

	friend BigUint operator+(BigUint a, const BigUint& b) {
		return a += b;
	}
	friend BigUint operator-(BigUint a, const BigUint& b) {
		return a -= b;
	}
	friend BigUint operator*(BigUint a, std::uint64_t b) {
		return a *= b;
	}
	friend BigUint operator/(BigUint a, std::uint64_t b) {
		return a /= b;
	}

	friend int compare(const BigUint& a, const BigUint& b);
	friend bool operator==(const BigUint& a, const BigUint& b) {
		return a.limbs_ == b.limbs_;
	}
	friend bool operator!=(const BigUint& a, const BigUint& b) {
		return !(a == b);
	}
	friend bool operator<(const BigUint& a, const BigUint& b) {
		return compare(a, b) < 0;
	}
	friend bool operator>(const BigUint& a, const BigUint& b) {
		return compare(a, b) > 0;
	}
	friend bool operator<=(const BigUint& a, const BigUint& b) {
		return compare(a, b) <= 0;
	}
	friend bool operator>=(const BigUint& a, const BigUint& b) {
		return compare(a, b) >= 0;
	}

private:
	void trim();

	std::vector<std::uint64_t> limbs_; // least significant first, no leading zeros
};

} // namespace itgm

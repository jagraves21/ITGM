// Tests for cpp/src/itgm/bigint.cpp
#include <doctest/doctest.h>

#include <algorithm>
#include <cstdint>
#include <string>

#include "itgm/bigint.hpp"

using itgm::BigUint;

TEST_CASE("small values round-trip through decimal and binary") {
	for (std::uint64_t v : {0ULL, 1ULL, 2ULL, 255ULL, 4294967295ULL, 4294967296ULL,
	                        18446744073709551615ULL}) {
		BigUint b(v);
		CHECK(b.to_decimal() == std::to_string(v));
		CHECK(BigUint::from_decimal(std::to_string(v)) == b);
		CHECK(b.fits_u64());
		CHECK(b.to_u64() == v);
		CHECK(BigUint::from_binary(b.to_binary(64)) == b);
	}
	CHECK(BigUint(0).is_zero());
	CHECK(BigUint(0).bit_length() == 0);
	CHECK(BigUint(1).bit_length() == 1);
	CHECK(BigUint(256).bit_length() == 9);
}

TEST_CASE("arithmetic past 64 bits") {
	// 2^100 = 1267650600228229401496703205376
	BigUint p(1);
	for (int i = 0; i < 100; ++i) {
		p *= 2;
	}
	CHECK(p.to_decimal() == "1267650600228229401496703205376");
	CHECK(p.bit_length() == 101);
	CHECK_FALSE(p.fits_u64());
	CHECK(p.to_binary(101) == "1" + std::string(100, '0'));
	CHECK(p.to_binary(103) == "001" + std::string(100, '0'));
	CHECK(doctest::Approx(p.log2()) == 100.0);

	BigUint q = p - BigUint(1);
	CHECK(q.to_binary(100) == std::string(100, '1'));
	CHECK(q + BigUint(1) == p);
	CHECK(q < p);
	CHECK(p > q);
	CHECK(compare(p, p) == 0);

	BigUint d = p;
	std::uint64_t r = d.divmod(1000000007ULL);
	CHECK(d * 1000000007ULL + BigUint(r) == p);
	CHECK((p / 1024).to_decimal() == "1237940039285380274899124224");
}

TEST_CASE("decimal parsing of large numbers") {
	const std::string text = "123456789012345678901234567890123456789";
	CHECK(BigUint::from_decimal(text).to_decimal() == text);
}

TEST_CASE("subtracting a larger number throws") {
	CHECK_THROWS(BigUint(1) - BigUint(2));
}

TEST_CASE("exact multiply-divide matches multiply then divide") {
	// Step C(n, t) to C(n, t + 1) for many n and t, both ways.
	for (std::uint64_t n : {5ULL, 64ULL, 1000ULL, 123457ULL, 4000000ULL}) {
		BigUint a(1);
		BigUint b(1);
		for (std::uint64_t t = 0; t < std::min<std::uint64_t>(n, 300); ++t) {
			a.mul_div_exact(n - t, t + 1);
			b *= n - t;
			b /= t + 1;
			REQUIRE(a == b);
		}
	}
	BigUint big =
	    BigUint::from_decimal("340282366920938463463374607431768211456"); // 2^128
	BigUint c = big;
	c.mul_div_exact(6, 4); // even divisor, shared factor
	CHECK(c.to_decimal() == "510423550381407695195061911147652317184");
	c = big;
	c.mul_div_exact(1ULL << 40, 1ULL << 36); // above 32 bits
	CHECK(c == big * 16);
	// Factors and divisors up to 62 bits, odd and even.
	for (std::uint64_t f :
	     {3ULL, (1ULL << 61) + 1, 4611686018427387847ULL, 1ULL << 50}) {
		for (std::uint64_t d : {7ULL, 1ULL << 33, (1ULL << 62) - 57, 6ULL << 40}) {
			BigUint x = big * d;
			x.mul_div_exact(f, d);
			CHECK(x == big * f);
		}
	}
	c = big;
	c.mul_div_exact(0, 7);
	CHECK(c.is_zero());
	CHECK_THROWS(c.mul_div_exact(1, 0));
}

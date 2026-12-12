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

namespace {

// A pseudo-random number of about bits bits.
BigUint random_big(std::uint64_t& state, std::uint64_t bits) {
	BigUint x;
	for (std::uint64_t i = 0; i < bits; i += 32) {
		state = state * 6364136223846793005ULL + 1442695040888963407ULL;
		x *= std::uint64_t{1} << 32;
		x += BigUint(state >> 32);
	}
	return x;
}

// a * b one 32-bit piece of b at a time, with multiplication by machine words.
BigUint slow_product(const BigUint& a, BigUint b) {
	BigUint out;
	BigUint shifted = a;
	while (!b.is_zero()) {
		const std::uint64_t piece = b.divmod(std::uint64_t{1} << 32);
		out += shifted * piece;
		shifted *= std::uint64_t{1} << 32;
	}
	return out;
}

} // namespace

TEST_CASE("multiplying big numbers matches word-by-word multiplication") {
	std::uint64_t state = 7;
	// Sizes on both sides of the Karatsuba threshold, balanced and not.
	for (std::uint64_t abits : {1ULL, 64ULL, 1000ULL, 1600ULL, 5000ULL, 20000ULL}) {
		for (std::uint64_t bbits : {1ULL, 70ULL, 1536ULL, 3000ULL, 9000ULL}) {
			const BigUint a = random_big(state, abits);
			const BigUint b = random_big(state, bbits);
			CAPTURE(abits);
			CAPTURE(bbits);
			CHECK(a * b == slow_product(a, b));
			CHECK(a * b == b * a);
		}
	}
	CHECK((BigUint() * random_big(state, 3000)).is_zero());
	// All-ones limbs stress the carries.
	const BigUint ones = BigUint::from_binary(std::string(4096, '1'));
	CHECK(ones * ones == slow_product(ones, ones));
}

TEST_CASE("exact division by big numbers") {
	std::uint64_t state = 11;
	for (std::uint64_t xbits : {100ULL, 3000ULL, 20000ULL}) {
		for (std::uint64_t dbits : {65ULL, 700ULL, 2500ULL, 6000ULL}) {
			for (std::uint64_t twos : {0ULL, 1ULL, 70ULL}) {
				const BigUint x = random_big(state, xbits);
				BigUint d = random_big(state, dbits);
				for (std::uint64_t t = 0; t < twos; ++t) {
					d *= 2;
				}
				const BigUint f = random_big(state, 300);
				BigUint y = x * d;
				y.mul_div_exact(f, d);
				CAPTURE(xbits);
				CAPTURE(dbits);
				CAPTURE(twos);
				CHECK(y == x * f);
			}
		}
	}
	BigUint z(5);
	CHECK_THROWS(z.mul_div_exact(BigUint(3), BigUint()));
}

TEST_CASE("products of ranges") {
	CHECK(BigUint::product_range(5, 5) == BigUint(1));
	CHECK(BigUint::product_range(0, 4).is_zero());
	CHECK(BigUint::product_range(1, 21).to_decimal() == "2432902008176640000"); // 20!
	BigUint f(1);
	for (std::uint64_t t = 1; t <= 300; ++t) {
		f *= t;
	}
	CHECK(BigUint::product_range(1, 301) == f);
	// Factors above 32 bits.
	const std::uint64_t big = 6000000000ULL;
	BigUint g(1);
	for (std::uint64_t t = big; t < big + 50; ++t) {
		g *= t;
	}
	CHECK(BigUint::product_range(big, big + 50) == g);
}

TEST_CASE("shifting right") {
	BigUint p = BigUint::from_binary("1" + std::string(200, '0') + "1011");
	p >>= 4;
	CHECK(p == BigUint::from_binary("1" + std::string(200, '0')));
	p >>= 136;
	CHECK(p == BigUint(std::uint64_t{1} << 63) * 2);
	p >>= 1000;
	CHECK(p.is_zero());
}

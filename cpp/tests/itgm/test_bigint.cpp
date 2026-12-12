// Tests for cpp/src/itgm/bigint.cpp
#include <doctest/doctest.h>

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

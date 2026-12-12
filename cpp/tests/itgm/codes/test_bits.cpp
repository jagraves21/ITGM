// Tests for cpp/src/itgm/codes/bits.cpp
#include <doctest/doctest.h>

#include "itgm/codes/bits.hpp"
#include "itgm/errors.hpp"

using namespace itgm;
using namespace itgm::codes;

TEST_CASE("bit strings") {
	Bits b = Bits::from_str("0110");
	CHECK(b.str() == "0110");
	CHECK(b.size() == 4);
	CHECK_FALSE(b.empty());
	CHECK(Bits().empty());
	CHECK(Bits::from_int(5, 6).str() == "000101");
	CHECK(Bits::from_int(0, 0).str() == "");
	CHECK(b.to_int() == BigUint(6));
	CHECK((b + Bits::from_str("1")).str() == "01101");
	CHECK_THROWS(Bits::from_str("012"));
	CHECK_THROWS(Bits::from_int(8, 3));
}

TEST_CASE("bytes pad the last byte with zeros") {
	Bits b = Bits::from_str("1010101111");
	std::vector<std::uint8_t> bytes = b.to_bytes();
	REQUIRE(bytes.size() == 2);
	CHECK(bytes[0] == 0xAB);
	CHECK(bytes[1] == 0xC0);
	CHECK(Bits::from_bytes(bytes, 10) == b);
}

TEST_CASE("writing and reading back") {
	BitWriter w;
	w.write(5, 3);
	w.write_bit(0);
	w.write_bits(Bits::from_str("11"));
	BigUint big(1);
	for (int i = 0; i < 70; ++i) {
		big *= 2;
	}
	w.write(big, 72);
	w.write(0, 0);
	CHECK(w.size() == 3 + 1 + 2 + 72);

	BitReader r(w.bits());
	CHECK(r.read(3) == 5);
	CHECK(r.read_bit() == 0);
	CHECK(r.read(2) == 3);
	CHECK(r.position() == 6);
	CHECK(r.read_big(72) == big);
	CHECK(r.at_end());
	CHECK(r.remaining() == 0);
	CHECK_THROWS_AS(r.read_bit(), DecodeError);
}

TEST_CASE("counting leading zeros") {
	BitReader r(std::string("0001"));
	CHECK(r.count_zeros() == 3); // and reads the 1
	CHECK(r.at_end());
	BitReader z(std::string("000"));
	CHECK_THROWS_AS(z.count_zeros(), DecodeError);
}

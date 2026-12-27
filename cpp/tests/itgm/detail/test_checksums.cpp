// Tests for cpp/src/itgm/detail/checksums.cpp
#include <doctest/doctest.h>

#include <string>

#include "itgm/detail/checksums.hpp"

using namespace itgm::detail;

// The expected values are those of zlib.
TEST_CASE("CRC-32") {
	CHECK(crc32("") == 0);
	CHECK(crc32("a") == 0xE8B7BE43);
	CHECK(crc32("123456789") == 0xCBF43926);
	CHECK(crc32("456789", crc32("123")) == 0xCBF43926);
	CHECK(crc32("The quick brown fox jumps over the lazy dog") == 0x414FA339);
	CHECK(crc32(std::string(100'000, '\xff')) == 0x68C6CEC4);
}

TEST_CASE("Adler-32") {
	CHECK(adler32("") == 1);
	CHECK(adler32("Wikipedia") == 0x11E60398);
	CHECK(adler32(std::string(100'000, '\xff')) == 0x149A302C);
}

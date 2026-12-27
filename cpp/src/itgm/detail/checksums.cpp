#include "itgm/detail/checksums.hpp"

#include <algorithm>
#include <array>
#include <cstddef>

namespace itgm::detail {

namespace {

using Tables = std::array<std::array<std::uint32_t, 256>, 8>;

// Entry [k][x] is the checksum's change for byte x with k bytes after it, so that
// eight bytes are done at a time.
constexpr Tables make_tables() {
	Tables t{};
	for (std::uint32_t x = 0; x < 256; ++x) {
		std::uint32_t c = x;
		for (int bit = 0; bit < 8; ++bit) {
			c = (c >> 1) ^ ((c & 1U) != 0 ? 0xEDB88320U : 0U);
		}
		t[0][x] = c;
	}
	for (std::size_t k = 1; k < 8; ++k) {
		for (std::size_t x = 0; x < 256; ++x) {
			t[k][x] = (t[k - 1][x] >> 8) ^ t[0][t[k - 1][x] & 0xFFU];
		}
	}
	return t;
}

constexpr Tables tables = make_tables();

std::uint32_t byte(std::string_view data, std::size_t i) {
	return static_cast<unsigned char>(data[i]);
}

} // namespace

std::uint32_t crc32(std::string_view data, std::uint32_t before) {
	std::uint32_t c = ~before;
	std::size_t i = 0;
	for (; i + 8 <= data.size(); i += 8) {
		std::uint32_t next = 0;
		for (std::size_t k = 0; k < 8; ++k) {
			const std::uint32_t old = k < 4 ? c >> (8 * k) : 0;
			next ^= tables[7 - k][(old ^ byte(data, i + k)) & 0xFFU];
		}
		c = next;
	}
	for (; i < data.size(); ++i) {
		c = (c >> 8) ^ tables[0][(c ^ byte(data, i)) & 0xFFU];
	}
	return ~c;
}

std::uint32_t adler32(std::string_view data) {
	constexpr std::uint32_t mod = 65521;
	constexpr std::size_t most = 5552; // bytes before b can overflow
	std::uint32_t a = 1;
	std::uint32_t b = 0;
	for (std::size_t i = 0; i < data.size();) {
		for (const std::size_t end = std::min(data.size(), i + most); i < end; ++i) {
			a += byte(data, i);
			b += a;
		}
		a %= mod;
		b %= mod;
	}
	return b << 16 | a;
}

} // namespace itgm::detail

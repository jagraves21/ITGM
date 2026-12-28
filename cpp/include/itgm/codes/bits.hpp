// itgm/codes/bits.hpp -- bit strings and bit-level reading and writing.
//
// A Bits is an immutable string of bits. BitWriter builds one by appending
// fixed-width unsigned integers, and BitReader reads them back. Bits are written
// most significant first.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "itgm/bigint.hpp"

namespace itgm::codes {

// An immutable string of bits, such as a codeword. str() gives the bits as '0'
// and '1' characters, and size() is the number of bits.
class Bits {
public:
	Bits() = default;
	// Throws CodeError unless text holds only '0' and '1'.
	explicit Bits(std::string text);

	// Parses "0010 0001"; spaces and underscores are ignored.
	static Bits from_str(const std::string& text);
	// value in binary, padded with leading zeros to width bits.
	static Bits from_int(std::uint64_t value, std::uint64_t width);
	// The first length bits of data (the inverse of to_bytes).
	static Bits from_bytes(const std::vector<std::uint8_t>& data, std::size_t length);

	// The bits padded with zeros at the end to a whole number of bytes.
	std::vector<std::uint8_t> to_bytes() const;
	// The bits read as one unsigned binary number (0 for no bits).
	BigUint to_int() const;

	const std::string& str() const {
		return s_;
	}
	std::size_t size() const {
		return s_.size();
	}
	bool empty() const {
		return s_.empty();
	}

	friend bool operator==(const Bits& a, const Bits& b) {
		return a.s_ == b.s_;
	}
	friend bool operator!=(const Bits& a, const Bits& b) {
		return !(a == b);
	}
	friend Bits operator+(const Bits& a, const Bits& b);

private:
	std::string s_;
};

// Appends bits; bits() returns everything written so far.
class BitWriter {
public:
	// Appends value as an unsigned width-bit number (width <= 64). Throws
	// CodeError if it does not fit.
	void write(std::uint64_t value, std::uint64_t width);
	// Appends value in width bits, for values of any size.
	void write(const BigUint& value, std::uint64_t width);
	// Appends a single bit (0 or 1).
	void write_bit(int bit);
	void write_bits(const Bits& bits);

	std::size_t size() const {
		return s_.size();
	}
	Bits bits() const {
		return Bits(s_);
	}

private:
	std::string s_;
};

// Reads bits from a Bits, from the front. Reading past the end throws
// DecodeError.
class BitReader {
public:
	// Starts reading at position, which must not be past the end.
	explicit BitReader(Bits bits, std::size_t position = 0)
	    : bits_(std::move(bits)), pos_(position) {}
	// Throws CodeError unless text holds only '0' and '1'.
	explicit BitReader(const std::string& text) : bits_(Bits(text)) {}

	// The number of bits read so far.
	std::size_t position() const {
		return pos_;
	}
	std::size_t remaining() const {
		return bits_.size() - pos_;
	}
	bool at_end() const {
		return pos_ == bits_.size();
	}

	// Reads width bits as an unsigned number (0 when width is 0). Throws
	// DecodeError if the number needs more than 64 bits.
	std::uint64_t read(std::uint64_t width);
	// Reads width bits as an unsigned number of any size.
	BigUint read_big(std::uint64_t width);
	int read_bit();
	// Reads 0 bits up to and including the next 1; returns how many 0s there were.
	std::uint64_t count_zeros();

private:
	void need(std::uint64_t width) const;

	Bits bits_;
	std::size_t pos_ = 0;
};

} // namespace itgm::codes

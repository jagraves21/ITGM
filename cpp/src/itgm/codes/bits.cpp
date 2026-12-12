#include "itgm/codes/bits.hpp"

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::codes {

Bits::Bits(std::string text) : s_(std::move(text)) {
	if (s_.find_first_not_of("01") != std::string::npos) {
		throw CodeError("bits must be a string of 0s and 1s, got " +
		                detail::py_repr(s_));
	}
}

Bits Bits::from_str(const std::string& text) {
	std::string s;
	for (char c : text) {
		if (c != ' ' && c != '_') {
			s += c;
		}
	}
	return Bits(std::move(s));
}

Bits Bits::from_int(std::uint64_t value, std::uint64_t width) {
	BitWriter w;
	w.write(value, width);
	return w.bits();
}

Bits Bits::from_bytes(const std::vector<std::uint8_t>& data, std::size_t length) {
	if (length > 8 * data.size()) {
		throw CodeError("cannot take " + std::to_string(length) + " bits from " +
		                std::to_string(data.size()) + " bytes");
	}
	std::string s;
	s.reserve(length);
	for (std::size_t i = 0; i < length; ++i) {
		s += ((data[i / 8] >> (7 - i % 8)) & 1U) ? '1' : '0';
	}
	return Bits(std::move(s));
}

std::vector<std::uint8_t> Bits::to_bytes() const {
	std::vector<std::uint8_t> out((s_.size() + 7) / 8, 0);
	for (std::size_t i = 0; i < s_.size(); ++i) {
		if (s_[i] == '1') {
			out[i / 8] = static_cast<std::uint8_t>(out[i / 8] | (0x80U >> (i % 8)));
		}
	}
	return out;
}

BigUint Bits::to_int() const {
	return BigUint::from_binary(s_);
}

Bits operator+(const Bits& a, const Bits& b) {
	Bits out;
	out.s_ = a.s_ + b.s_;
	return out;
}

void BitWriter::write(std::uint64_t value, std::uint64_t width) {
	if (width < 64 && (value >> width) != 0) {
		throw CodeError("value " + std::to_string(value) + " does not fit in " +
		                std::to_string(width) + " bits");
	}
	if (width > 64) {
		s_.append(width - 64, '0');
		width = 64;
	}
	for (std::uint64_t i = width; i-- > 0;) {
		s_ += ((value >> i) & 1U) ? '1' : '0';
	}
}

void BitWriter::write(const BigUint& value, std::uint64_t width) {
	s_ += value.to_binary(width);
}

void BitWriter::write_bit(int bit) {
	if (bit != 0 && bit != 1) {
		throw CodeError("a bit must be 0 or 1, got " + std::to_string(bit));
	}
	s_ += bit ? '1' : '0';
}

void BitWriter::write_bits(const Bits& bits) {
	s_ += bits.str();
}

void BitReader::need(std::uint64_t width) const {
	const std::uint64_t end = pos_ + width;
	if (end > bits_.size()) {
		throw DecodeError("codeword ends after " + std::to_string(bits_.size()) +
		                  " bits; needed " + std::to_string(end - bits_.size()) +
		                  " more");
	}
}

std::uint64_t BitReader::read(std::uint64_t width) {
	if (width == 0) {
		return 0;
	}
	need(width);
	if (width > 64) {
		throw DecodeError("a " + std::to_string(width) +
		                  "-bit number is too large to read");
	}
	std::uint64_t v = 0;
	const std::string& s = bits_.str();
	for (std::uint64_t i = 0; i < width; ++i) {
		v = (v << 1) | (s[pos_ + i] == '1' ? 1U : 0U);
	}
	pos_ += width;
	return v;
}

BigUint BitReader::read_big(std::uint64_t width) {
	if (width == 0) {
		return BigUint();
	}
	need(width);
	BigUint v = BigUint::from_binary(bits_.str().substr(pos_, width));
	pos_ += width;
	return v;
}

int BitReader::read_bit() {
	return static_cast<int>(read(1));
}

std::uint64_t BitReader::count_zeros() {
	const std::size_t i = bits_.str().find('1', pos_);
	if (i == std::string::npos) {
		throw DecodeError("codeword ends inside a run of zeros");
	}
	const std::uint64_t zeros = i - pos_;
	pos_ = i + 1;
	return zeros;
}

} // namespace itgm::codes

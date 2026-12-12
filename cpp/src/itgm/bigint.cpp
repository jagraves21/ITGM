#include "itgm/bigint.hpp"

#include <algorithm>
#include <cmath>

#include "itgm/errors.hpp"

namespace itgm {

BigUint::BigUint(std::uint64_t value) {
	while (value) {
		limbs_.push_back(static_cast<std::uint32_t>(value));
		value >>= 32;
	}
}

void BigUint::trim() {
	while (!limbs_.empty() && limbs_.back() == 0) {
		limbs_.pop_back();
	}
}

BigUint BigUint::from_binary(const std::string& bits) {
	BigUint out;
	const std::size_t n = bits.size();
	out.limbs_.assign((n + 31) / 32, 0);
	for (std::size_t i = 0; i < n; ++i) {
		const char c = bits[n - 1 - i];
		if (c == '1') {
			out.limbs_[i / 32] |= std::uint32_t{1} << (i % 32);
		} else if (c != '0') {
			throw CodeError("bits must be 0s and 1s");
		}
	}
	out.trim();
	return out;
}

BigUint BigUint::from_decimal(const std::string& text) {
	BigUint out;
	for (char c : text) {
		if (c < '0' || c > '9') {
			throw CodeError("not a decimal number: " + text);
		}
		out *= 10;
		out += BigUint(static_cast<std::uint64_t>(c - '0'));
	}
	return out;
}

std::uint64_t BigUint::bit_length() const {
	if (limbs_.empty()) {
		return 0;
	}
	std::uint32_t top = limbs_.back();
	std::uint64_t bits = 0;
	while (top) {
		++bits;
		top >>= 1;
	}
	return 32 * (limbs_.size() - 1) + bits;
}

std::uint64_t BigUint::to_u64() const {
	if (!fits_u64()) {
		throw CodeError("value does not fit in 64 bits");
	}
	std::uint64_t v = 0;
	for (std::size_t i = limbs_.size(); i-- > 0;) {
		v = (v << 32) | limbs_[i];
	}
	return v;
}

double BigUint::to_double() const {
	double v = 0.0;
	for (std::size_t i = limbs_.size(); i-- > 0;) {
		v = v * 4294967296.0 + limbs_[i];
	}
	return v;
}

double BigUint::log2() const {
	const std::uint64_t bits = bit_length();
	if (bits <= 1000) {
		return std::log2(to_double());
	}
	// Keep the top 64 bits: value = top * 2^shift.
	const std::uint64_t shift = bits - 64;
	double top = 0.0;
	for (std::uint64_t i = 0; i < 64; ++i) {
		const std::uint64_t b = shift + 63 - i;
		const bool bit = (limbs_[b / 32] >> (b % 32)) & 1U;
		top = top * 2.0 + (bit ? 1.0 : 0.0);
	}
	return std::log2(top) + static_cast<double>(shift);
}

std::string BigUint::to_binary(std::uint64_t width) const {
	const std::uint64_t bits = bit_length();
	if (bits > width) {
		throw CodeError("value " + to_decimal() + " does not fit in " +
		                std::to_string(width) + " bits");
	}
	std::string out(width, '0');
	for (std::uint64_t i = 0; i < bits; ++i) {
		if ((limbs_[i / 32] >> (i % 32)) & 1U) {
			out[width - 1 - i] = '1';
		}
	}
	return out;
}

std::string BigUint::to_decimal() const {
	if (limbs_.empty()) {
		return "0";
	}
	BigUint v = *this;
	std::string out;
	while (!v.is_zero()) {
		std::uint64_t r = v.divmod(1000000000);
		for (int i = 0; i < 9; ++i) {
			out += static_cast<char>('0' + r % 10);
			r /= 10;
			if (v.is_zero() && r == 0) {
				break;
			}
		}
	}
	while (out.size() > 1 && out.back() == '0') {
		out.pop_back();
	}
	std::reverse(out.begin(), out.end());
	return out;
}

BigUint& BigUint::operator+=(const BigUint& other) {
	if (other.limbs_.size() > limbs_.size()) {
		limbs_.resize(other.limbs_.size(), 0);
	}
	std::uint64_t carry = 0;
	for (std::size_t i = 0; i < limbs_.size(); ++i) {
		std::uint64_t s = carry + limbs_[i];
		if (i < other.limbs_.size()) {
			s += other.limbs_[i];
		}
		limbs_[i] = static_cast<std::uint32_t>(s);
		carry = s >> 32;
		if (!carry && i >= other.limbs_.size()) {
			break;
		}
	}
	if (carry) {
		limbs_.push_back(static_cast<std::uint32_t>(carry));
	}
	return *this;
}

BigUint& BigUint::operator-=(const BigUint& other) {
	if (compare(*this, other) < 0) {
		throw CodeError("BigUint subtraction would be negative");
	}
	std::int64_t borrow = 0;
	for (std::size_t i = 0; i < limbs_.size(); ++i) {
		std::int64_t d = static_cast<std::int64_t>(limbs_[i]) - borrow;
		if (i < other.limbs_.size()) {
			d -= other.limbs_[i];
		}
		if (d < 0) {
			d += std::int64_t{1} << 32;
			borrow = 1;
		} else {
			borrow = 0;
		}
		limbs_[i] = static_cast<std::uint32_t>(d);
		if (!borrow && i >= other.limbs_.size()) {
			break;
		}
	}
	trim();
	return *this;
}

void BigUint::mul_u32(std::uint32_t factor) {
	std::uint64_t carry = 0;
	for (auto& limb : limbs_) {
		const std::uint64_t p = static_cast<std::uint64_t>(limb) * factor + carry;
		limb = static_cast<std::uint32_t>(p);
		carry = p >> 32;
	}
	if (carry) {
		limbs_.push_back(static_cast<std::uint32_t>(carry));
	}
	trim();
}

BigUint& BigUint::operator*=(std::uint64_t factor) {
	const auto lo = static_cast<std::uint32_t>(factor);
	const auto hi = static_cast<std::uint32_t>(factor >> 32);
	if (hi == 0) {
		mul_u32(lo);
		return *this;
	}
	BigUint high = *this;
	high.mul_u32(hi);
	if (!high.is_zero()) {
		high.limbs_.insert(high.limbs_.begin(), 0);
	}
	mul_u32(lo);
	*this += high;
	return *this;
}

std::uint64_t BigUint::divmod(std::uint64_t divisor) {
	if (divisor == 0) {
		throw CodeError("BigUint division by zero");
	}
	if (divisor <= 0xffffffffULL) {
		std::uint64_t rem = 0;
		for (std::size_t i = limbs_.size(); i-- > 0;) {
			const std::uint64_t cur = (rem << 32) | limbs_[i];
			limbs_[i] = static_cast<std::uint32_t>(cur / divisor);
			rem = cur % divisor;
		}
		trim();
		return rem;
	}
	if (divisor >> 63) {
		throw CodeError("BigUint divisor must be below 2^63");
	}
	// Bit by bit: the remainder stays below 2 * divisor < 2^64.
	std::uint64_t rem = 0;
	for (std::size_t i = limbs_.size(); i-- > 0;) {
		std::uint32_t q = 0;
		for (int b = 31; b >= 0; --b) {
			rem = (rem << 1) | ((limbs_[i] >> b) & 1U);
			q <<= 1;
			if (rem >= divisor) {
				rem -= divisor;
				q |= 1U;
			}
		}
		limbs_[i] = q;
	}
	trim();
	return rem;
}

namespace {

std::uint64_t gcd_u64(std::uint64_t a, std::uint64_t b) {
	while (b) {
		const std::uint64_t t = a % b;
		a = b;
		b = t;
	}
	return a;
}

// The inverse of an odd d modulo 2^32, by Newton's iteration.
std::uint32_t inverse_mod_2_32(std::uint32_t d) {
	std::uint32_t inv = d; // right in the low 3 bits, as d * d = 1 (mod 8)
	for (int i = 0; i < 4; ++i) {
		inv *= 2U - d * inv;
	}
	return inv;
}

} // namespace

BigUint& BigUint::mul_div_exact(std::uint64_t factor, std::uint64_t divisor) {
	if (divisor == 0) {
		throw CodeError("BigUint division by zero");
	}
	const std::uint64_t g = gcd_u64(factor, divisor);
	if (g > 1) {
		factor /= g;
		divisor /= g;
	}
	if (factor == 0 || limbs_.empty()) {
		limbs_.clear();
		return *this;
	}
	if (factor >> 63 || divisor >> 63) {
		*this *= factor;
		return *this /= divisor;
	}
	// The divisor is 2^shift * odd. Exact division by the odd part goes from the
	// least significant limb up (Jebelean's method), as multiplication does, so
	// both happen in one pass; the shift comes after. Products of a 32-bit limb
	// and a 64-bit factor are split into 32-bit halves to stay in 64 bits.
	int shift = 0;
	while (!(divisor & 1U)) {
		divisor >>= 1;
		++shift;
	}
	const std::uint64_t f_lo = factor & 0xffffffffULL;
	const std::uint64_t f_hi = factor >> 32;
	const std::uint64_t d_lo = divisor & 0xffffffffULL;
	const std::uint64_t d_hi = divisor >> 32;
	const std::uint32_t inv = inverse_mod_2_32(static_cast<std::uint32_t>(d_lo));
	std::uint64_t mul_carry = 0; // (product so far) >> 32, below 2^64
	std::uint64_t borrow = 0;    // below 2^63 + 1
	auto step = [&](std::uint32_t x) {
		// Subtract the borrow's low half; its high half carries to the next limb.
		const std::uint64_t b_lo = borrow & 0xffffffffULL;
		const std::uint32_t t = x - static_cast<std::uint32_t>(b_lo);
		const std::uint64_t under = x < b_lo ? 1 : 0;
		const std::uint32_t q = t * inv;
		// t = q * divisor - c * 2^32 for the c added to the next borrow.
		const std::uint64_t qd_hi = ((q * d_lo) >> 32) + q * d_hi;
		borrow = qd_hi + under + (borrow >> 32);
		return q;
	};
	for (auto& limb : limbs_) {
		const std::uint64_t lo = limb * f_lo;
		const std::uint64_t s = (lo & 0xffffffffULL) + (mul_carry & 0xffffffffULL);
		mul_carry = (lo >> 32) + limb * f_hi + (mul_carry >> 32) + (s >> 32);
		limb = step(static_cast<std::uint32_t>(s));
	}
	while (mul_carry) {
		limbs_.push_back(step(static_cast<std::uint32_t>(mul_carry)));
		mul_carry >>= 32;
	}
	trim();
	const auto whole = static_cast<std::size_t>(shift / 32);
	const int bits = shift % 32;
	limbs_.erase(limbs_.begin(), limbs_.begin() + static_cast<std::ptrdiff_t>(
	                                                  std::min(whole, limbs_.size())));
	if (bits) {
		std::uint32_t carry = 0;
		for (std::size_t i = limbs_.size(); i-- > 0;) {
			const std::uint32_t limb = limbs_[i];
			limbs_[i] = (limb >> bits) | carry;
			carry = limb << (32 - bits);
		}
		trim();
	}
	return *this;
}

BigUint& BigUint::operator/=(std::uint64_t divisor) {
	divmod(divisor);
	return *this;
}

int compare(const BigUint& a, const BigUint& b) {
	if (a.limbs_.size() != b.limbs_.size()) {
		return a.limbs_.size() < b.limbs_.size() ? -1 : 1;
	}
	for (std::size_t i = a.limbs_.size(); i-- > 0;) {
		if (a.limbs_[i] != b.limbs_[i]) {
			return a.limbs_[i] < b.limbs_[i] ? -1 : 1;
		}
	}
	return 0;
}

} // namespace itgm

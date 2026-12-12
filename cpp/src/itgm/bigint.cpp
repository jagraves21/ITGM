#include "itgm/bigint.hpp"

#include <algorithm>
#include <cmath>
#include <utility>

#if defined(_MSC_VER) && !defined(__clang__)
#include <intrin.h>
#endif

#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"

namespace itgm {

namespace {

using Limb = std::uint64_t;
using Limbs = std::vector<Limb>;

// The 128-bit product a * b as (high, low) words.
inline Limb mul_wide(Limb a, Limb b, Limb& high) {
#if defined(__SIZEOF_INT128__)
	__extension__ using U128 = unsigned __int128;
	const U128 p = static_cast<U128>(a) * b;
	high = static_cast<Limb>(p >> 64);
	return static_cast<Limb>(p);
#elif defined(_MSC_VER) && defined(_M_X64)
	return _umul128(a, b, &high);
#elif defined(_MSC_VER) && defined(_M_ARM64)
	high = __umulh(a, b);
	return a * b;
#else
	const Limb a0 = a & 0xffffffffULL;
	const Limb a1 = a >> 32;
	const Limb b0 = b & 0xffffffffULL;
	const Limb b1 = b >> 32;
	const Limb p00 = a0 * b0;
	const Limb p01 = a0 * b1;
	const Limb p10 = a1 * b0;
	const Limb p11 = a1 * b1;
	const Limb mid = (p00 >> 32) + (p01 & 0xffffffffULL) + (p10 & 0xffffffffULL);
	high = p11 + (p01 >> 32) + (p10 >> 32) + (mid >> 32);
	return (mid << 32) | (p00 & 0xffffffffULL);
#endif
}

// a * b + c + d as (high, low); never overflows 128 bits.
inline Limb mul_add(Limb a, Limb b, Limb c, Limb d, Limb& high) {
	Limb lo = mul_wide(a, b, high);
	lo += c;
	high += lo < c ? 1 : 0;
	lo += d;
	high += lo < d ? 1 : 0;
	return lo;
}

void trim_limbs(Limbs& a) {
	while (!a.empty() && a.back() == 0) {
		a.pop_back();
	}
}

int bit_width(Limb x) {
	int bits = 0;
	while (x) {
		++bits;
		x >>= 1;
	}
	return bits;
}

} // namespace

BigUint::BigUint(std::uint64_t value) {
	if (value) {
		limbs_.push_back(value);
	}
}

void BigUint::trim() {
	trim_limbs(limbs_);
}

BigUint BigUint::from_binary(const std::string& bits) {
	BigUint out;
	const std::size_t n = bits.size();
	out.limbs_.assign((n + 63) / 64, 0);
	for (std::size_t i = 0; i < n; ++i) {
		const char c = bits[n - 1 - i];
		if (c == '1') {
			out.limbs_[i / 64] |= Limb{1} << (i % 64);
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
	return 64 * (limbs_.size() - 1) +
	       static_cast<std::uint64_t>(bit_width(limbs_.back()));
}

std::uint64_t BigUint::to_u64() const {
	if (!fits_u64()) {
		throw CodeError("value does not fit in 64 bits");
	}
	return limbs_.empty() ? 0 : limbs_[0];
}

double BigUint::to_double() const {
	double v = 0.0;
	for (std::size_t i = limbs_.size(); i-- > 0;) {
		v = v * 18446744073709551616.0 + static_cast<double>(limbs_[i]);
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
		const bool bit = (limbs_[b / 64] >> (b % 64)) & 1U;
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
		if ((limbs_[i / 64] >> (i % 64)) & 1U) {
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
	Limb carry = 0;
	for (std::size_t i = 0; i < limbs_.size(); ++i) {
		if (i >= other.limbs_.size() && !carry) {
			break;
		}
		const Limb b = i < other.limbs_.size() ? other.limbs_[i] : 0;
		Limb s = limbs_[i] + carry;
		Limb c = s < carry ? 1 : 0;
		s += b;
		c += s < b ? 1 : 0;
		limbs_[i] = s;
		carry = c;
	}
	if (carry) {
		limbs_.push_back(carry);
	}
	return *this;
}

BigUint& BigUint::operator-=(const BigUint& other) {
	if (compare(*this, other) < 0) {
		throw CodeError("BigUint subtraction would be negative");
	}
	Limb borrow = 0;
	for (std::size_t i = 0; i < limbs_.size(); ++i) {
		if (i >= other.limbs_.size() && !borrow) {
			break;
		}
		const Limb a = limbs_[i];
		const Limb b = i < other.limbs_.size() ? other.limbs_[i] : 0;
		const Limb d = a - b - borrow;
		borrow = (a < b || (a == b && borrow)) ? 1 : 0;
		limbs_[i] = d;
	}
	trim();
	return *this;
}

BigUint& BigUint::operator*=(std::uint64_t factor) {
	if (factor == 0) {
		limbs_.clear();
		return *this;
	}
	Limb carry = 0;
	for (auto& limb : limbs_) {
		Limb high;
		limb = mul_add(limb, factor, carry, 0, high);
		carry = high;
	}
	if (carry) {
		limbs_.push_back(carry);
	}
	return *this;
}

std::uint64_t BigUint::divmod(std::uint64_t divisor) {
	if (divisor == 0) {
		throw CodeError("BigUint division by zero");
	}
	if (divisor <= 0xffffffffULL) {
		// Two 32-bit halves per limb, so no 128-bit division is needed.
		std::uint64_t rem = 0;
		for (std::size_t i = limbs_.size(); i-- > 0;) {
			const Limb x = limbs_[i];
			const std::uint64_t hi = (rem << 32) | (x >> 32);
			const std::uint64_t qh = hi / divisor;
			rem = hi % divisor;
			const std::uint64_t lo = (rem << 32) | (x & 0xffffffffULL);
			const std::uint64_t ql = lo / divisor;
			rem = lo % divisor;
			limbs_[i] = (qh << 32) | ql;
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
		Limb q = 0;
		for (int b = 63; b >= 0; --b) {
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

// The inverse of an odd d modulo 2^64, by Newton's iteration.
Limb inverse_mod_2_64(Limb d) {
	Limb inv = d; // right in the low 3 bits, as d * d = 1 (mod 8)
	for (int i = 0; i < 5; ++i) {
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
	// The divisor is 2^shift * odd. Exact division by the odd part goes from the
	// least significant limb up (Jebelean's method), as multiplication does, so
	// both happen in one pass; the shift comes after.
	int shift = 0;
	while (!(divisor & 1U)) {
		divisor >>= 1;
		++shift;
	}
	const Limb inv = inverse_mod_2_64(divisor);
	Limb mul_carry = 0;
	Limb borrow = 0; // below the divisor + 1
	auto step = [&](Limb x) {
		const Limb t = x - borrow;
		const Limb under = x < borrow ? 1 : 0;
		const Limb q = t * inv;
		// q * divisor = t + high * 2^64, so high carries to the next limb.
		Limb high;
		mul_wide(q, divisor, high);
		borrow = high + under;
		return q;
	};
	for (auto& limb : limbs_) {
		Limb high;
		const Limb lo = mul_add(limb, factor, mul_carry, 0, high);
		mul_carry = high;
		limb = step(lo);
	}
	if (mul_carry) {
		limbs_.push_back(step(mul_carry));
	}
	trim();
	return *this >>= static_cast<std::uint64_t>(shift);
}

BigUint& BigUint::operator/=(std::uint64_t divisor) {
	divmod(divisor);
	return *this;
}

BigUint& BigUint::operator>>=(std::uint64_t bits) {
	const auto whole =
	    static_cast<std::size_t>(std::min<std::uint64_t>(bits / 64, limbs_.size()));
	limbs_.erase(limbs_.begin(), limbs_.begin() + static_cast<std::ptrdiff_t>(whole));
	const auto rest = static_cast<int>(bits % 64);
	if (rest && !limbs_.empty()) {
		Limb carry = 0;
		for (std::size_t i = limbs_.size(); i-- > 0;) {
			const Limb limb = limbs_[i];
			limbs_[i] = (limb >> rest) | carry;
			carry = limb << (64 - rest);
		}
	}
	trim();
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

// -- multiplication and exact division of big numbers ------------------------------

namespace {

// Below this many limbs in the shorter factor, multiplication is schoolbook.
constexpr std::size_t karatsuba_threshold = 24;

// out[0 .. na+nb) += a * b, schoolbook; out has room for the carries.
void mul_school(const Limb* a, std::size_t na, const Limb* b, std::size_t nb,
                Limb* out) {
	for (std::size_t i = 0; i < na; ++i) {
		const Limb ai = a[i];
		if (ai == 0) {
			continue;
		}
		Limb carry = 0;
		for (std::size_t j = 0; j < nb; ++j) {
			Limb high;
			out[i + j] = mul_add(ai, b[j], out[i + j], carry, high);
			carry = high;
		}
		for (std::size_t k = i + nb; carry; ++k) {
			out[k] += carry;
			carry = out[k] < carry ? 1 : 0;
		}
	}
}

// a += b * 2^(64 shift); a is long enough to hold the sum.
void add_at(Limbs& a, const Limb* b, std::size_t nb, std::size_t shift) {
	Limb carry = 0;
	for (std::size_t i = 0; i < nb; ++i) {
		Limb& x = a[shift + i];
		Limb s = x + carry;
		Limb c = s < carry ? 1 : 0;
		s += b[i];
		c += s < b[i] ? 1 : 0;
		x = s;
		carry = c;
	}
	for (std::size_t k = shift + nb; carry; ++k) {
		a[k] += carry;
		carry = a[k] < carry ? 1 : 0;
	}
}

// a -= b, for a >= b.
void sub_in_place(Limbs& a, const Limbs& b) {
	Limb borrow = 0;
	for (std::size_t i = 0; i < a.size(); ++i) {
		if (i >= b.size() && !borrow) {
			break;
		}
		const Limb x = a[i];
		const Limb y = i < b.size() ? b[i] : 0;
		a[i] = x - y - borrow;
		borrow = (x < y || (x == y && borrow)) ? 1 : 0;
	}
}

Limbs add_limbs(const Limb* a, std::size_t na, const Limb* b, std::size_t nb) {
	if (na < nb) {
		std::swap(a, b);
		std::swap(na, nb);
	}
	Limbs out(a, a + na);
	out.push_back(0);
	add_at(out, b, nb, 0);
	trim_limbs(out);
	return out;
}

Limbs mul_limbs(const Limb* a, std::size_t na, const Limb* b, std::size_t nb);

// a * b for na >= nb >= karatsuba_threshold.
Limbs mul_karatsuba(const Limb* a, std::size_t na, const Limb* b, std::size_t nb) {
	Limbs out(na + nb + 1, 0);
	if (na >= 2 * nb) {
		// Unbalanced: multiply b by one nb-limb slice of a at a time.
		for (std::size_t i = 0; i < na; i += nb) {
			const std::size_t len = std::min(nb, na - i);
			Limbs part = mul_limbs(a + i, len, b, nb);
			trim_limbs(part);
			add_at(out, part.data(), part.size(), i);
		}
		out.resize(na + nb);
		return out;
	}
	const std::size_t h = na / 2; // nb > h, as na < 2 nb
	Limbs z0 = mul_limbs(a, h, b, h);
	Limbs z2 = mul_limbs(a + h, na - h, b + h, nb - h);
	const Limbs sa = add_limbs(a, h, a + h, na - h);
	const Limbs sb = add_limbs(b, h, b + h, nb - h);
	Limbs z1 = mul_limbs(sa.data(), sa.size(), sb.data(), sb.size());
	trim_limbs(z0);
	trim_limbs(z2);
	sub_in_place(z1, z0);
	sub_in_place(z1, z2);
	trim_limbs(z1);
	add_at(out, z0.data(), z0.size(), 0);
	add_at(out, z1.data(), z1.size(), h);
	add_at(out, z2.data(), z2.size(), 2 * h);
	out.resize(na + nb);
	return out;
}

// a * b, untrimmed: na + nb limbs.
Limbs mul_limbs(const Limb* a, std::size_t na, const Limb* b, std::size_t nb) {
	if (na < nb) {
		std::swap(a, b);
		std::swap(na, nb);
	}
	if (nb == 0) {
		return Limbs(na, 0);
	}
	if (nb < karatsuba_threshold) {
		Limbs out(na + nb + 1, 0);
		mul_school(a, na, b, nb, out.data());
		out.resize(na + nb);
		return out;
	}
	return mul_karatsuba(a, na, b, nb);
}

// a * b mod 2^(64 n).
Limbs mul_low(const Limbs& a, const Limbs& b, std::size_t n) {
	Limbs out =
	    mul_limbs(a.data(), std::min(a.size(), n), b.data(), std::min(b.size(), n));
	out.resize(n, 0);
	return out;
}

// The inverse of an odd q modulo 2^(64 n), by Newton's iteration.
Limbs inverse_mod(const Limbs& q, std::size_t n) {
	Limbs x{inverse_mod_2_64(q[0])};
	std::size_t p = 1;
	while (p < n) {
		p = std::min(2 * p, n);
		// x = x * (2 - q x) mod 2^(64 p)
		Limbs t = mul_low(q, x, p);
		Limb carry = 1; // negate: ~t + 1
		for (auto& limb : t) {
			limb = ~limb + carry;
			carry = (carry && limb == 0) ? 1 : 0;
		}
		carry = 2;
		for (std::size_t i = 0; i < t.size() && carry; ++i) {
			t[i] += carry;
			carry = t[i] < carry ? 1 : 0;
		}
		x = mul_low(x, t, p);
	}
	return x;
}

// x / q for an odd q that divides x exactly (Hensel division, one block of q's
// length at a time from the least significant end).
Limbs exact_div_odd(Limbs x, const Limbs& q) {
	const std::size_t m = q.size();
	if (x.size() < m) {
		return {};
	}
	const std::size_t qlen = x.size() - m + 1;
	const std::size_t block = std::min(m, qlen);
	const Limbs inv = inverse_mod(q, block);
	Limbs out(qlen, 0);
	x.push_back(0);
	for (std::size_t pos = 0; pos < qlen; pos += block) {
		detail::poll_interrupt();
		const std::size_t len = std::min(block, qlen - pos);
		const Limbs low(x.begin() + static_cast<std::ptrdiff_t>(pos),
		                x.begin() + static_cast<std::ptrdiff_t>(pos + len));
		Limbs qb = mul_low(low, inv, len);
		trim_limbs(qb);
		if (qb.empty()) {
			continue;
		}
		std::copy(qb.begin(), qb.end(), out.begin() + static_cast<std::ptrdiff_t>(pos));
		Limbs sub = mul_limbs(qb.data(), qb.size(), q.data(), q.size());
		trim_limbs(sub);
		// x -= sub * 2^(64 pos)
		Limb borrow = 0;
		for (std::size_t i = 0; i < sub.size() || borrow; ++i) {
			const Limb xi = x[pos + i];
			const Limb si = i < sub.size() ? sub[i] : 0;
			x[pos + i] = xi - si - borrow;
			borrow = (xi < si || (xi == si && borrow)) ? 1 : 0;
		}
	}
	trim_limbs(out);
	return out;
}

} // namespace

BigUint operator*(const BigUint& a, const BigUint& b) {
	BigUint out;
	out.limbs_ =
	    mul_limbs(a.limbs_.data(), a.limbs_.size(), b.limbs_.data(), b.limbs_.size());
	out.trim();
	return out;
}

BigUint& BigUint::mul_div_exact(const BigUint& factor, const BigUint& divisor) {
	if (divisor.is_zero()) {
		throw CodeError("BigUint division by zero");
	}
	if (divisor.fits_u64() && factor.fits_u64()) {
		return mul_div_exact(factor.to_u64(), divisor.to_u64());
	}
	// divisor = 2^shift * odd
	std::size_t z = 0;
	while (divisor.limbs_[z] == 0) {
		++z;
	}
	std::uint64_t shift = 64 * z;
	Limb low = divisor.limbs_[z];
	while (!(low & 1U)) {
		low >>= 1;
		++shift;
	}
	BigUint odd = divisor;
	odd >>= shift;
	BigUint x = *this * factor;
	limbs_ = exact_div_odd(std::move(x.limbs_), odd.limbs_);
	trim();
	return *this >>= shift;
}

BigUint BigUint::product_range(std::uint64_t lo, std::uint64_t hi) {
	if (lo >= hi) {
		return BigUint(1);
	}
	if (lo == 0) {
		return BigUint();
	}
	// Leaves: runs of factors whose product fits in 64 bits; then a product tree.
	std::vector<BigUint> level;
	std::uint64_t acc = 1;
	for (std::uint64_t t = lo; t < hi; ++t) {
		if (acc > ~std::uint64_t{0} / t) {
			level.emplace_back(acc);
			acc = 1;
		}
		acc *= t;
	}
	level.emplace_back(acc);
	while (level.size() > 1) {
		std::vector<BigUint> next;
		next.reserve((level.size() + 1) / 2);
		for (std::size_t i = 0; i + 1 < level.size(); i += 2) {
			next.push_back(level[i] * level[i + 1]);
		}
		if (level.size() % 2) {
			next.push_back(std::move(level.back()));
		}
		level = std::move(next);
	}
	return std::move(level.front());
}

} // namespace itgm

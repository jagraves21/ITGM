#include "itgm/codes/subsets.hpp"

#include <algorithm>
#include <array>
#include <cmath>

#include "itgm/codes/integers.hpp"
#include "itgm/errors.hpp"

namespace itgm::codes {

namespace {

// Below this many elements, lengths are computed from exact binomials.
constexpr std::uint64_t exact_limit = 1024;
// Relative distance from an integer below which a float lg is recomputed exactly.
constexpr double tolerance = 1e-9;

void check_nk(std::uint64_t n, std::uint64_t k) {
	if (k > n) {
		throw CodeError("cannot choose " + std::to_string(k) + " of " +
		                std::to_string(n));
	}
}

// Remembers a function of n <= exact_limit and k <= n / 2. Scoring patterns asks for
// the same few binomials over and over, above all when the graphs are small.
template <typename Value>
class Remembered {
public:
	template <typename Compute>
	Value get(std::uint64_t n, std::uint64_t k, Compute&& compute) {
		const auto key = static_cast<std::uint32_t>(n * (exact_limit / 2 + 1) + k + 1);
		Entry& entry = entries_[key % entries_.size()];
		if (entry.key != key) {
			entry = {key, compute()};
		}
		return entry.value;
	}

private:
	struct Entry {
		std::uint32_t key = 0; // 0 is no key
		Value value = 0;
	};
	std::array<Entry, 4096> entries_;
};

double lg_binomial_float(std::uint64_t n, std::uint64_t k) {
	if (n <= exact_limit) {
		thread_local Remembered<double> known;
		k = std::min(k, n - k);
		return known.get(n, k, [&] { return binomial(n, k).log2(); });
	}
	const double value = std::lgamma(static_cast<double>(n) + 1.0) -
	                     std::lgamma(static_cast<double>(k) + 1.0) -
	                     std::lgamma(static_cast<double>(n - k) + 1.0);
	return std::max(0.0, value / std::log(2.0));
}

std::uint64_t ceil_lg_big(const BigUint& n) {
	return (n - BigUint(1)).bit_length();
}

} // namespace

namespace {

// Applies x = x * a / b for a run of steps whose every partial result is a whole
// number (as when stepping binomial coefficients), several steps per pass over x:
// the factors are gathered while their products fit in 64 bits.
class Steps {
public:
	explicit Steps(BigUint& x) : x_(x) {}
	Steps(const Steps&) = delete;
	Steps& operator=(const Steps&) = delete;
	~Steps() {
		flush();
	}
	void add(std::uint64_t a, std::uint64_t b) {
		if (!fits(num_, a) || !fits(den_, b)) {
			flush();
		}
		num_ *= a;
		den_ *= b;
	}

private:
	static bool fits(std::uint64_t acc, std::uint64_t f) {
		return f == 0 || acc <= ~std::uint64_t{0} / f;
	}
	void flush() {
		if (num_ != 1 || den_ != 1) {
			x_.mul_div_exact(num_, den_);
		}
		num_ = den_ = 1;
	}
	BigUint& x_;
	std::uint64_t num_ = 1;
	std::uint64_t den_ = 1;
};

// Below these sizes, binomial steps go one machine word of factors at a time;
// above them, a run of steps is one big multiplication and one exact division.
constexpr std::uint64_t jump_steps = 48;
constexpr std::uint64_t jump_bits = 2048;

bool worth_jump(const BigUint& x, std::uint64_t steps) {
	return steps >= jump_steps && x.bit_length() >= jump_bits;
}

// x = x * (num_lo .. num_hi-1) / (den_lo .. den_hi-1), exact.
void jump(BigUint& x, std::uint64_t num_lo, std::uint64_t num_hi, std::uint64_t den_lo,
          std::uint64_t den_hi) {
	x.mul_div_exact(BigUint::product_range(num_lo, num_hi),
	                BigUint::product_range(den_lo, den_hi));
}

// lg C(x, i) from lgamma, for x >= i.
double lg_binomial_estimate(std::uint64_t x, std::uint64_t i) {
	return (std::lgamma(static_cast<double>(x) + 1.0) -
	        std::lgamma(static_cast<double>(i) + 1.0) -
	        std::lgamma(static_cast<double>(x - i) + 1.0)) /
	       std::log(2.0);
}

// For c = C(d, i) > r: moves c and d down to C(x, i) for the smallest x whose
// estimated lg C(x, i) is still safely above lg r, in one jump. If the estimate
// was wrong and C(x, i) <= r, c and d are left as they were.
void jump_down(BigUint& c, std::uint64_t& d, std::uint64_t i, const BigUint& r) {
	const double target = r.is_zero() ? 0.0 : r.log2();
	const double margin = 1e-7 * std::max(1.0, target) + 1e-6;
	auto above = [&](std::uint64_t x) {
		return lg_binomial_estimate(x, i) > target + margin;
	};
	if (!above(d)) {
		return;
	}
	std::uint64_t lo = i;
	std::uint64_t hi = d;
	while (lo < hi) {
		const std::uint64_t mid = lo + (hi - lo) / 2;
		if (above(mid)) {
			hi = mid;
		} else {
			lo = mid + 1;
		}
	}
	if (!worth_jump(c, d - hi)) {
		return;
	}
	// C(d, i) -> C(hi, i) = C(d, i) * (hi+1-i .. d-i) / (hi+1 .. d), or C(hi, i)
	// from scratch (i factors) when that is shorter.
	BigUint next;
	if (d - hi > i) {
		next = BigUint(1);
		jump(next, hi - i + 1, hi + 1, 1, i + 1);
	} else {
		next = c;
		jump(next, hi + 1 - i, d + 1 - i, hi + 1, d + 1);
	}
	if (next > r) {
		c = std::move(next);
		d = hi;
	}
}

} // namespace

BigUint binomial(std::uint64_t n, std::uint64_t k) {
	if (k > n) {
		return BigUint();
	}
	k = std::min(k, n - k);
	if (k >= jump_steps) {
		// lg C(n, k) >= k lg(n / k) >= k bits, so big enough to jump.
		BigUint r(1);
		jump(r, n - k + 1, n + 1, 1, k + 1);
		return r;
	}
	BigUint r(1);
	{
		Steps steps(r);
		for (std::uint64_t t = 0; t < k; ++t) {
			steps.add(n - t, t + 1);
		}
	}
	return r;
}

double lg_binomial(std::uint64_t n, std::uint64_t k) {
	check_nk(n, k);
	return lg_binomial_float(n, k);
}

std::uint64_t ceil_lg_binomial(std::uint64_t n, std::uint64_t k) {
	check_nk(n, k);
	k = std::min(k, n - k);
	if (k == 0) {
		return 0;
	}
	if (n <= exact_limit) {
		thread_local Remembered<std::uint64_t> known;
		return known.get(n, k, [&] { return ceil_lg_big(binomial(n, k)); });
	}
	const double value = lg_binomial_float(n, k);
	const double nearest = std::round(value);
	if (std::fabs(value - nearest) <= tolerance * std::max(1.0, value)) {
		return ceil_lg_big(binomial(n, k));
	}
	return static_cast<std::uint64_t>(std::ceil(value));
}

std::vector<std::uint64_t> sorted_subset(std::vector<std::uint64_t> subset,
                                         std::uint64_t n) {
	std::sort(subset.begin(), subset.end());
	for (std::uint64_t x : subset) {
		if (x >= n) {
			throw CodeError("subset element " + std::to_string(x) + " is not in 0 .. " +
			                (n ? std::to_string(n - 1) : std::string("-1")));
		}
	}
	if (std::adjacent_find(subset.begin(), subset.end()) != subset.end()) {
		throw CodeError("subset elements must be distinct");
	}
	return subset;
}

BigUint rank_subset(std::vector<std::uint64_t> subset, std::uint64_t n) {
	const auto items = sorted_subset(std::move(subset), n);
	const std::uint64_t k = items.size();
	// lex rank = C(n, k) - 1 - colex rank of {n-1-x}. The mirrored elements a_i,
	// taken from the largest x down, increase with i, so C(a_i, i) is updated from
	// C(a_{i-1}, i-1) step by step, or rebuilt when that is cheaper.
	BigUint colex;
	BigUint cur;
	std::uint64_t ca = 0;
	bool valid = false;
	for (std::uint64_t i = 1; i <= k; ++i) {
		const std::uint64_t a = n - 1 - items[k - i];
		if (valid && !cur.is_zero()) {
			// C(ca, i-1) -> C(ca, i)
			if (ca >= i) {
				cur.mul_div_exact(ca - i + 1, i);
			} else {
				cur = BigUint();
			}
		}
		if (!valid || cur.is_zero() || a - ca > i) {
			cur = binomial(a, i);
		} else if (worth_jump(cur, a - ca)) {
			// C(ca, i) -> C(a, i) = C(ca, i) * (ca+1 .. a) / (ca+1-i .. a-i)
			jump(cur, ca + 1, a + 1, ca + 1 - i, a + 1 - i);
		} else {
			// C(t, i) -> C(t + 1, i) for t = ca .. a-1, a few steps per pass.
			Steps steps(cur);
			for (std::uint64_t t = ca; t < a; ++t) {
				steps.add(t + 1, t + 1 - i);
			}
		}
		colex += cur;
		ca = a;
		valid = true;
	}
	return binomial(n, k) - BigUint(1) - colex;
}

std::vector<std::uint64_t> unrank_subset(const BigUint& rank, std::uint64_t n,
                                         std::uint64_t k) {
	check_nk(n, k);
	const BigUint total = binomial(n, k);
	if (rank >= total) {
		throw CodeError("rank " + rank.to_decimal() + " is not in 0 .. " +
		                (total - BigUint(1)).to_decimal());
	}
	BigUint r = total - BigUint(1) - rank; // colex rank of the mirrored subset
	std::vector<std::uint64_t> out;
	out.reserve(k);
	std::uint64_t d = n;
	BigUint c;
	bool have = false; // c = C(d, i) carried over from the last step
	for (std::uint64_t i = k; i >= 1; --i) {
		// C(d, i+1) -> C(d-1, i) = C(d, i+1) * (i+1) / d
		if (have && !c.is_zero() && d > 0) {
			c.mul_div_exact(i + 1, d);
			d -= 1;
		} else {
			d -= 1;
			c = binomial(d, i);
		}
		if (c > r && r.is_zero()) {
			d = i - 1; // C(d, i) = 0 exactly when d < i
			c = BigUint();
		} else if (c > r) {
			if (c.bit_length() >= jump_bits) {
				jump_down(c, d, i, r);
			}
			// Take at once the steps C(d, i) -> C(d-1, i) that keep a floating-point
			// estimate of C(d, i) more than a bit above r; the rest one by one.
			const double target = r.log2() + 1.0;
			double estimate = c.log2();
			Steps steps(c);
			while (d > i) {
				estimate +=
				    std::log2(static_cast<double>(d - i) / static_cast<double>(d));
				if (estimate <= target) {
					break;
				}
				steps.add(d - i, d);
				d -= 1;
			}
		}
		while (c > r) {
			c.mul_div_exact(d - i, d);
			d -= 1;
		}
		out.push_back(n - 1 - d);
		r -= c;
		have = true;
	}
	return out;
}

std::uint64_t subset_length(std::uint64_t n, std::uint64_t k) {
	return ceil_lg_binomial(n, k);
}

double subset_theoretical_length(std::uint64_t n, std::uint64_t k) {
	return lg_binomial(n, k);
}

void subset_encode(BitWriter& writer, std::vector<std::uint64_t> subset,
                   std::uint64_t n) {
	const auto items = sorted_subset(std::move(subset), n);
	const std::uint64_t k = items.size();
	writer.write(rank_subset(items, n), ceil_lg_binomial(n, k));
}

std::vector<std::uint64_t> subset_decode(BitReader& reader, std::uint64_t n,
                                         std::uint64_t k) {
	check_nk(n, k);
	const BigUint rank = reader.read_big(ceil_lg_binomial(n, k));
	const BigUint total = binomial(n, k);
	if (rank >= total) {
		throw DecodeError("subset rank " + rank.to_decimal() + " is not below C(" +
		                  std::to_string(n) + ", " + std::to_string(k) + ")");
	}
	return unrank_subset(rank, n, k);
}

std::uint64_t quasi_uniform_subset_length(std::vector<std::uint64_t> subset) {
	std::sort(subset.begin(), subset.end());
	if (subset.empty()) {
		throw CodeError("the quasi-uniform subset code needs a non-empty set");
	}
	const std::uint64_t m = ceil_lg(subset.back() + 1);
	const std::uint64_t k = subset.size();
	return gamma_length(m + 1) + gamma_length(k) +
	       ceil_lg_binomial(std::uint64_t{1} << m, k);
}

void quasi_uniform_subset_encode(BitWriter& writer, std::vector<std::uint64_t> subset) {
	std::sort(subset.begin(), subset.end());
	if (subset.empty()) {
		throw CodeError("the quasi-uniform subset code needs non-negative elements");
	}
	const std::uint64_t m = ceil_lg(subset.back() + 1);
	gamma_encode(writer, m + 1);
	gamma_encode(writer, subset.size());
	subset_encode(writer, subset, std::uint64_t{1} << m);
}

std::vector<std::uint64_t> quasi_uniform_subset_decode(BitReader& reader) {
	const std::uint64_t m = gamma_decode(reader) - 1;
	const std::uint64_t k = gamma_decode(reader);
	if (m >= 63 || k > (std::uint64_t{1} << m)) {
		throw DecodeError("a set of " + std::to_string(k) +
		                  " elements cannot fit below 2^" + std::to_string(m));
	}
	return subset_decode(reader, std::uint64_t{1} << m, k);
}

} // namespace itgm::codes

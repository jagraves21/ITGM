#include "itgm/codes/subsets.hpp"

#include <algorithm>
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

double lg_binomial_float(std::uint64_t n, std::uint64_t k) {
	if (n <= exact_limit) {
		return binomial(n, k).log2();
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
// the factors are gathered while their products fit in 62 bits.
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
		return f == 0 || acc <= (std::uint64_t{1} << 62) / f;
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

} // namespace

BigUint binomial(std::uint64_t n, std::uint64_t k) {
	if (k > n) {
		return BigUint();
	}
	k = std::min(k, n - k);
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
		return ceil_lg_big(binomial(n, k));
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

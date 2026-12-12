#include "itgm/codes/matrix.hpp"

#include "itgm/codes/subsets.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::codes {

const char* count_code_name(CountCode code) {
	switch (code) {
	case CountCode::k_minus_n_plus_1:
		return "k-n+1";
	case CountCode::k:
		return "k";
	case CountCode::k_plus_1:
		return "k+1";
	}
	return "?";
}

CountCode count_code_from_name(const std::string& name) {
	for (CountCode c : count_codes) {
		if (name == count_code_name(c)) {
			return c;
		}
	}
	throw CodeError("unknown count code " + detail::py_repr(name) +
	                "; expected one of k-n+1, k, k+1");
}

std::uint64_t count_value(CountCode code, std::uint64_t k, std::uint64_t,
                          std::uint64_t n) {
	switch (code) {
	case CountCode::k:
		if (k < 1) {
			throw CodeError("count code K cannot send k = 0");
		}
		return k;
	case CountCode::k_plus_1:
		return k + 1;
	case CountCode::k_minus_n_plus_1:
		if (k < n) {
			throw CodeError("count code KMinusNPlus1 needs k >= n, got k = " +
			                std::to_string(k) + ", n = " + std::to_string(n));
		}
		return k - n + 1;
	}
	return 0;
}

std::uint64_t count_from_value(CountCode code, std::uint64_t value, std::uint64_t,
                               std::uint64_t n) {
	switch (code) {
	case CountCode::k:
		return value;
	case CountCode::k_plus_1:
		return value - 1;
	case CountCode::k_minus_n_plus_1:
		return value + n - 1;
	}
	return 0;
}

namespace {

void check_fits(std::uint64_t m, std::uint64_t n, std::uint64_t k) {
	if (k > m * n) {
		throw CodeError(std::to_string(k) + " ones do not fit in a " +
		                std::to_string(m) + " x " + std::to_string(n) + " matrix");
	}
}

} // namespace

std::uint64_t matrix_length(std::uint64_t m, std::uint64_t n, std::uint64_t k,
                            CountCode count_code, IntegerCode integer_code) {
	if (n == 0 || m == 0) {
		return 0;
	}
	check_fits(m, n, k);
	return integer_length(integer_code, count_value(count_code, k, m, n)) +
	       ceil_lg_binomial(m * n, k);
}

double matrix_theoretical_length(std::uint64_t m, std::uint64_t n, std::uint64_t k,
                                 CountCode count_code, IntegerCode integer_code) {
	if (n == 0 || m == 0) {
		return 0;
	}
	check_fits(m, n, k);
	return static_cast<double>(
	           integer_length(integer_code, count_value(count_code, k, m, n))) +
	       lg_binomial(m * n, k);
}

void matrix_encode(BitWriter& writer, std::vector<std::uint64_t> positions,
                   std::uint64_t m, std::uint64_t n, CountCode count_code,
                   IntegerCode integer_code) {
	if (n == 0 || m == 0) {
		if (!positions.empty()) {
			throw CodeError("a " + std::to_string(m) + " x " + std::to_string(n) +
			                " matrix has no positions");
		}
		return;
	}
	const auto items = sorted_subset(std::move(positions), m * n);
	const std::uint64_t k = items.size();
	integer_encode(integer_code, writer, count_value(count_code, k, m, n));
	writer.write(rank_subset(items, m * n), ceil_lg_binomial(m * n, k));
}

std::vector<std::uint64_t> matrix_decode(BitReader& reader, std::uint64_t m,
                                         std::uint64_t n, CountCode count_code,
                                         IntegerCode integer_code) {
	if (n == 0 || m == 0) {
		return {};
	}
	const std::uint64_t value = integer_decode(integer_code, reader);
	if (count_code == CountCode::k_plus_1 && value == 0) {
		throw DecodeError("decoded a negative number of ones (-1)");
	}
	const std::uint64_t k = count_from_value(count_code, value, m, n);
	if (k > m * n) {
		throw DecodeError(std::to_string(k) + " ones do not fit in a " +
		                  std::to_string(m) + " x " + std::to_string(n) + " matrix");
	}
	const BigUint rank = reader.read_big(ceil_lg_binomial(m * n, k));
	const BigUint total = binomial(m * n, k);
	if (rank >= total) {
		throw DecodeError("matrix rank " + rank.to_decimal() + " is not below C(" +
		                  std::to_string(m * n) + ", " + std::to_string(k) + ")");
	}
	return unrank_subset(rank, m * n, k);
}

std::uint64_t sized_matrix_length(std::uint64_t m, std::uint64_t n, std::uint64_t k,
                                  CountCode count_code, IntegerCode integer_code) {
	return integer_length(integer_code, m) + integer_length(integer_code, n) +
	       matrix_length(m, n, k, count_code, integer_code);
}

void sized_matrix_encode(BitWriter& writer, std::vector<std::uint64_t> positions,
                         std::uint64_t m, std::uint64_t n, CountCode count_code,
                         IntegerCode integer_code) {
	integer_encode(integer_code, writer, m);
	integer_encode(integer_code, writer, n);
	matrix_encode(writer, std::move(positions), m, n, count_code, integer_code);
}

SizedMatrix sized_matrix_decode(BitReader& reader, CountCode count_code,
                                IntegerCode integer_code) {
	SizedMatrix out;
	out.m = integer_decode(integer_code, reader);
	out.n = integer_decode(integer_code, reader);
	out.positions = matrix_decode(reader, out.m, out.n, count_code, integer_code);
	return out;
}

} // namespace itgm::codes

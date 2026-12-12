#include "itgm/codes/integers.hpp"

#include <cmath>
#include <vector>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::codes {

namespace {

void check_min(const char* name, std::uint64_t value, std::uint64_t minimum) {
	if (value < minimum) {
		throw CodeError(std::string(name) + " must be an int >= " +
		                std::to_string(minimum) + ", got " + std::to_string(value));
	}
}

} // namespace

std::uint64_t bit_length(std::uint64_t n) {
	std::uint64_t b = 0;
	while (n) {
		++b;
		n >>= 1;
	}
	return b;
}

std::uint64_t ceil_lg(std::uint64_t n) {
	check_min("n", n, 1);
	return bit_length(n - 1);
}

// -- Elias gamma ------------------------------------------------------------------

std::uint64_t gamma_length(std::uint64_t n) {
	check_min("gamma argument", n, 1);
	return 2 * bit_length(n) - 1;
}

void gamma_encode(BitWriter& writer, std::uint64_t n) {
	check_min("gamma argument", n, 1);
	const std::uint64_t b = bit_length(n);
	writer.write(0, b - 1);
	writer.write(n, b);
}

std::uint64_t gamma_decode(BitReader& reader) {
	const std::uint64_t zeros = reader.count_zeros();
	if (zeros >= 62) {
		throw DecodeError("decoded integer is too large");
	}
	return (std::uint64_t{1} << zeros) | reader.read(zeros);
}

// -- Elias delta ------------------------------------------------------------------

std::uint64_t delta_length(std::uint64_t n) {
	check_min("delta argument", n, 1);
	const std::uint64_t b = bit_length(n);
	return gamma_length(b) + b - 1;
}

void delta_encode(BitWriter& writer, std::uint64_t n) {
	check_min("delta argument", n, 1);
	const std::uint64_t b = bit_length(n);
	gamma_encode(writer, b);
	writer.write(n - (std::uint64_t{1} << (b - 1)), b - 1);
}

std::uint64_t delta_decode(BitReader& reader) {
	const std::uint64_t b = gamma_decode(reader);
	if (b > 62) {
		throw DecodeError("decoded integer is too large");
	}
	return (std::uint64_t{1} << (b - 1)) | reader.read(b - 1);
}

// -- Elias omega ------------------------------------------------------------------

namespace {

std::vector<std::uint64_t> omega_groups(std::uint64_t n) {
	std::vector<std::uint64_t> groups;
	while (n > 1) {
		groups.push_back(n);
		n = bit_length(n) - 1;
	}
	return {groups.rbegin(), groups.rend()};
}

} // namespace

std::uint64_t omega_length(std::uint64_t n) {
	check_min("omega argument", n, 1);
	std::uint64_t total = 1;
	for (std::uint64_t v : omega_groups(n)) {
		total += bit_length(v);
	}
	return total;
}

void omega_encode(BitWriter& writer, std::uint64_t n) {
	check_min("omega argument", n, 1);
	for (std::uint64_t v : omega_groups(n)) {
		writer.write(v, bit_length(v));
	}
	writer.write_bit(0);
}

std::uint64_t omega_decode(BitReader& reader) {
	std::uint64_t n = 1;
	while (reader.read_bit()) {
		if (n >= 62) {
			throw DecodeError("decoded integer is too large");
		}
		n = (std::uint64_t{1} << n) | reader.read(n);
	}
	return n;
}

// -- integer codes for the graph codes ---------------------------------------------

const char* integer_code_name(IntegerCode code) {
	switch (code) {
	case IntegerCode::delta:
		return "delta";
	case IntegerCode::gamma:
		return "gamma";
	case IntegerCode::omega:
		return "omega";
	}
	return "?";
}

IntegerCode integer_code_from_name(const std::string& name) {
	for (IntegerCode c : integer_codes) {
		if (name == integer_code_name(c)) {
			return c;
		}
	}
	throw CodeError("unknown integer code " + detail::py_repr(name) +
	                "; expected one of delta, gamma, omega");
}

void integer_encode(IntegerCode code, BitWriter& writer, std::uint64_t n) {
	switch (code) {
	case IntegerCode::delta:
		return delta_encode(writer, n);
	case IntegerCode::gamma:
		return gamma_encode(writer, n);
	case IntegerCode::omega:
		return omega_encode(writer, n);
	}
}

std::uint64_t integer_decode(IntegerCode code, BitReader& reader) {
	switch (code) {
	case IntegerCode::delta:
		return delta_decode(reader);
	case IntegerCode::gamma:
		return gamma_decode(reader);
	case IntegerCode::omega:
		return omega_decode(reader);
	}
	return 0;
}

std::uint64_t integer_length(IntegerCode code, std::uint64_t n) {
	switch (code) {
	case IntegerCode::delta:
		return delta_length(n);
	case IntegerCode::gamma:
		return gamma_length(n);
	case IntegerCode::omega:
		return omega_length(n);
	}
	return 0;
}

// -- fixed-length code U_n --------------------------------------------------------

std::uint64_t uniform_length(std::uint64_t n) {
	check_min("alphabet size", n, 1);
	return ceil_lg(n);
}

double uniform_theoretical_length(std::uint64_t n) {
	check_min("alphabet size", n, 1);
	return std::log2(static_cast<double>(n));
}

void uniform_encode(BitWriter& writer, std::uint64_t value, std::uint64_t n) {
	check_min("alphabet size", n, 1);
	if (value >= n) {
		throw CodeError("value " + std::to_string(value) + " is not in 0 .. " +
		                std::to_string(n - 1));
	}
	writer.write(value, ceil_lg(n));
}

std::uint64_t uniform_decode(BitReader& reader, std::uint64_t n) {
	check_min("alphabet size", n, 1);
	const std::uint64_t value = reader.read(ceil_lg(n));
	if (value >= n) {
		throw DecodeError("value " + std::to_string(value) + " is not in 0 .. " +
		                  std::to_string(n - 1));
	}
	return value;
}

// -- quasi-uniform integer code (Chapter 3) ---------------------------------------

std::uint64_t quasi_uniform_length(std::uint64_t n) {
	check_min("value", n, 1);
	const std::uint64_t m = ceil_lg(n);
	return gamma_length(m + 1) + m;
}

void quasi_uniform_encode(BitWriter& writer, std::uint64_t n) {
	check_min("value", n, 1);
	const std::uint64_t m = ceil_lg(n);
	gamma_encode(writer, m + 1);
	writer.write(n - 1, m);
}

std::uint64_t quasi_uniform_decode(BitReader& reader) {
	const std::uint64_t m = gamma_decode(reader) - 1;
	return reader.read(m) + 1;
}

} // namespace itgm::codes

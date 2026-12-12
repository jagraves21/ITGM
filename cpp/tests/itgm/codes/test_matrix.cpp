// Tests for cpp/src/itgm/codes/matrix.cpp
#include <doctest/doctest.h>

#include <cstdint>
#include <string>
#include <vector>

#include "itgm/codes/matrix.hpp"
#include "itgm/errors.hpp"

#include "support.hpp"

using namespace itgm;
using namespace itgm::codes;

namespace {

struct Case {
	CountCode code;
	std::vector<std::uint64_t> positions;
	std::uint64_t m, n;
	std::string bits, sized;
	double theoretical;
};

// From the Python implementation (itgm.codes.matrix).
const std::vector<Case> cases = {
    {CountCode::k_minus_n_plus_1,
	 {0, 4, 5, 9},
	 3,
	 4,
	 "1001110000",
	 "0101011001001110000",
	 9.951284715},
    {CountCode::k_minus_n_plus_1, {1}, 2, 1, "11", "0100111", 2.0},
    {CountCode::k_minus_n_plus_1,
	 {0, 1, 2, 3, 4, 5},
	 2,
	 3,
	 "01100",
	 "0100010101100",
	 5.0},
    {CountCode::k,
	 {0, 4, 5, 9},
	 3,
	 4,
	 "01100001110000",
	 "01010110001100001110000",
	 13.951284715},
    {CountCode::k, {1}, 2, 1, "11", "0100111", 2.0},
    {CountCode::k_plus_1,
	 {0, 4, 5, 9},
	 3,
	 4,
	 "01101001110000",
	 "01010110001101001110000",
	 13.951284715},
    {CountCode::k_plus_1, {1}, 2, 1, "01001", "0100101001", 5.0},
    {CountCode::k_plus_1, {0, 1, 2, 3, 4, 5}, 2, 3, "01111", "0100010101111", 5.0},
};

} // namespace

TEST_CASE("matrix codewords match Python") {
	for (const Case& c : cases) {
		CAPTURE(count_code_name(c.code));
		CAPTURE(c.bits);
		const std::uint64_t k = c.positions.size();
		BitWriter w;
		matrix_encode(w, c.positions, c.m, c.n, c.code);
		CHECK(w.bits().str() == c.bits);
		CHECK(matrix_length(c.m, c.n, k, c.code) == c.bits.size());
		CHECK(itgm_test::close(matrix_theoretical_length(c.m, c.n, k, c.code),
		                       c.theoretical));
		BitReader r(c.bits);
		CHECK(matrix_decode(r, c.m, c.n, c.code) == c.positions);

		BitWriter s;
		sized_matrix_encode(s, c.positions, c.m, c.n, c.code);
		CHECK(s.bits().str() == c.sized);
		CHECK(sized_matrix_length(c.m, c.n, k, c.code) == c.sized.size());
		BitReader sr(c.sized);
		SizedMatrix d = sized_matrix_decode(sr, c.code);
		CHECK(d.m == c.m);
		CHECK(d.n == c.n);
		CHECK(d.positions == c.positions);
	}
}

TEST_CASE("count codes") {
	CHECK(std::string(count_code_name(CountCode::k_minus_n_plus_1)) == "k-n+1");
	CHECK(count_code_from_name("k+1") == CountCode::k_plus_1);
	CHECK_THROWS(count_code_from_name("k-1"));
	for (CountCode code :
	     {CountCode::k_minus_n_plus_1, CountCode::k, CountCode::k_plus_1}) {
		CHECK(count_from_value(code, count_value(code, 7, 3, 4), 3, 4) == 7);
	}
}

TEST_CASE("counts a code cannot send") {
	auto message = [](auto run) {
		try {
			run();
		} catch (const CodeError& e) {
			return std::string(e.what());
		}
		return std::string("no error");
	};
	CHECK(message([] {
		      BitWriter w;
		      matrix_encode(w, {0}, 2, 2, CountCode::k_minus_n_plus_1);
	      }) == "count code KMinusNPlus1 needs k >= n, got k = 1, n = 2");
	CHECK(message([] {
		      BitWriter w;
		      matrix_encode(w, {}, 2, 1, CountCode::k);
	      }) == "count code K cannot send k = 0");
}

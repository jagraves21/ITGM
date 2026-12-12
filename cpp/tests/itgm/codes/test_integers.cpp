// Tests for cpp/src/itgm/codes/integers.cpp
#include <doctest/doctest.h>

#include <cmath>
#include <cstdint>
#include <string>

#include "itgm/codes/integers.hpp"
#include "itgm/errors.hpp"

#include "support.hpp"

using namespace itgm;
using namespace itgm::codes;

namespace {

template <typename Write>
std::string bits_of(Write write) {
	BitWriter w;
	write(w);
	return w.bits().str();
}

} // namespace

TEST_CASE("Elias codes and the quasi-uniform code match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/integers.json");
	for (const auto& c : data.at("integers")) {
		const std::uint64_t n = c.at("n");
		CAPTURE(n);
		for (IntegerCode code :
		     {IntegerCode::delta, IntegerCode::gamma, IntegerCode::omega}) {
			const std::string expected = c.at(integer_code_name(code));
			CHECK(bits_of([&](BitWriter& w) { integer_encode(code, w, n); }) ==
			      expected);
			CHECK(integer_length(code, n) == expected.size());
			BitReader r(expected);
			CHECK(integer_decode(code, r) == n);
			CHECK(r.at_end());
		}
		const std::string q = c.at("quasi_uniform");
		CHECK(bits_of([&](BitWriter& w) { quasi_uniform_encode(w, n); }) == q);
		CHECK(quasi_uniform_length(n) == q.size());
		BitReader r(q);
		CHECK(quasi_uniform_decode(r) == n);
	}
}

TEST_CASE("the fixed-length code matches the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/integers.json");
	for (const auto& c : data.at("uniform")) {
		const std::uint64_t n = c.at("n");
		const std::uint64_t value = c.at("value");
		const std::string expected = c.at("bits");
		CHECK(bits_of([&](BitWriter& w) { uniform_encode(w, value, n); }) == expected);
		CHECK(uniform_length(n) == expected.size());
		CHECK(itgm_test::close(uniform_theoretical_length(n), c.at("theoretical")));
		BitReader r(expected);
		CHECK(uniform_decode(r, n) == value);
	}
}

TEST_CASE("names and errors") {
	CHECK(integer_code_from_name("gamma") == IntegerCode::gamma);
	CHECK(std::string(integer_code_name(IntegerCode::omega)) == "omega");
	CHECK_THROWS(integer_code_from_name("zeta"));
	BitWriter w;
	CHECK_THROWS_AS(gamma_encode(w, 0), CodeError);
	CHECK_THROWS_AS(uniform_encode(w, 3, 3), CodeError);
	CHECK(ceil_lg(1) == 0);
	CHECK(ceil_lg(5) == 3);
	CHECK(ceil_lg(8) == 3);
	CHECK(bit_length(8) == 4);
}

TEST_CASE("integers below 2^62 round-trip; larger ones encode but do not decode") {
	for (std::uint64_t n : {(std::uint64_t(1) << 62) - 1, std::uint64_t(1) << 61}) {
		for (IntegerCode code :
		     {IntegerCode::delta, IntegerCode::gamma, IntegerCode::omega}) {
			BitWriter w;
			integer_encode(code, w, n);
			CHECK(w.size() == integer_length(code, n));
			BitReader r(w.bits());
			CHECK(integer_decode(code, r) == n);
		}
	}
	for (IntegerCode code :
	     {IntegerCode::delta, IntegerCode::gamma, IntegerCode::omega}) {
		BitWriter w;
		integer_encode(code, w, UINT64_MAX);
		CHECK(w.size() == integer_length(code, UINT64_MAX));
		BitReader r(w.bits());
		CHECK_THROWS_AS(integer_decode(code, r), DecodeError);
	}
}

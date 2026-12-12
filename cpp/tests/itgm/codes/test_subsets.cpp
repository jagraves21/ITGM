// Tests for cpp/src/itgm/codes/subsets.cpp
#include <doctest/doctest.h>

#include <cstdint>
#include <string>
#include <vector>

#include "itgm/codes/subsets.hpp"
#include "itgm/errors.hpp"

#include "support.hpp"

using namespace itgm;
using namespace itgm::codes;

TEST_CASE("binomials and their logarithms match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/subsets.json");
	for (const auto& c : data.at("binomials")) {
		const std::uint64_t n = c.at("n");
		const std::uint64_t k = c.at("k");
		CAPTURE(n);
		CAPTURE(k);
		CHECK(binomial(n, k).to_decimal() == c.at("binomial").get<std::string>());
		CHECK(ceil_lg_binomial(n, k) == c.at("ceil_lg").get<std::uint64_t>());
		CHECK(itgm_test::close(lg_binomial(n, k), c.at("lg")));
		CHECK(subset_length(n, k) == c.at("ceil_lg").get<std::uint64_t>());
	}
}

TEST_CASE("subset ranks and codewords match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/subsets.json");
	for (const auto& c : data.at("ranks")) {
		const std::uint64_t n = c.at("n");
		const std::vector<std::uint64_t> subset = c.at("subset");
		const std::string bits = c.at("bits");
		BigUint rank = rank_subset(subset, n);
		CHECK(rank.to_decimal() == c.at("rank").get<std::string>());
		CHECK(unrank_subset(rank, n, subset.size()) == subset);
		BitWriter w;
		subset_encode(w, subset, n);
		CHECK(w.bits().str() == bits);
		BitReader r(bits);
		CHECK(subset_decode(r, n, subset.size()) == subset);
		CHECK(r.at_end());
	}
}

TEST_CASE("the quasi-uniform subset code round-trips") {
	for (const std::vector<std::uint64_t>& s :
	     {std::vector<std::uint64_t>{0}, {3, 1, 2}, {0, 100, 1000}}) {
		BitWriter w;
		quasi_uniform_subset_encode(w, s);
		CHECK(w.size() == quasi_uniform_subset_length(s));
		BitReader r(w.bits());
		CHECK(quasi_uniform_subset_decode(r) == sorted_subset(s, 1001));
	}
}

TEST_CASE("bad subsets") {
	CHECK(sorted_subset({2, 0}, 3) == std::vector<std::uint64_t>{0, 2});
	CHECK_THROWS_AS(sorted_subset({3}, 3), CodeError);
	CHECK_THROWS_AS(sorted_subset({1, 1}, 3), CodeError);
	CHECK(binomial(3, 5).is_zero());
	BitWriter w;
	CHECK_THROWS_AS(quasi_uniform_subset_encode(w, {}), CodeError);
}

// Tests for cpp/src/itgm/compression/detail/symmetry.cpp
#include <doctest/doctest.h>

#include <algorithm>
#include <numeric>
#include <random>
#include <set>
#include <utility>
#include <vector>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/permutations.hpp"
#include "itgm/compression/detail/symmetry.hpp"

#include "compression_support.hpp"

using namespace itgm;
using codes::Permutation;
using compression::detail::first_way;
using compression::detail::twins;
using itgm_test::undirected;

namespace {

bool is_automorphism(const Graph& g, const Permutation& a) {
	std::vector<int> edges(g.num_edges());
	std::iota(edges.begin(), edges.end(), 0);
	return codes::relabel(g, codes::inverse(a), edges) == g;
}

// The conditions choose the first of the ways that each embedding stands for, and the
// twins are the pairs that can be swapped.
void check(const Graph& g, std::mt19937& rng) {
	CAPTURE(g.repr());
	const int n = g.num_vertices();
	std::vector<Permutation> group;
	Permutation a = codes::identity(n);
	do {
		if (is_automorphism(g, a)) {
			group.push_back(a);
		}
	} while (std::next_permutation(a.begin(), a.end()));
	const auto pairs = first_way(g);
	std::vector<int> f(static_cast<std::size_t>(2 * n));
	std::iota(f.begin(), f.end(), 0);
	for (int i = 0; i < 5; ++i) {
		std::shuffle(f.begin(), f.end(), rng);
		std::vector<std::vector<int>> ways, met;
		for (const Permutation& b : group) {
			ways.push_back(codes::compose(f, b));
			const std::vector<int>& way = ways.back();
			if (std::all_of(pairs.begin(), pairs.end(), [&](const auto& p) {
				    return way[static_cast<std::size_t>(p.first)] <
					       way[static_cast<std::size_t>(p.second)];
			    })) {
				met.push_back(way);
			}
		}
		REQUIRE(met.size() == 1);
		CHECK(met.front() == *std::min_element(ways.begin(), ways.end()));
	}
	std::set<std::pair<int, int>> alike, swaps;
	for (const std::vector<int>& xs : twins(g)) {
		for (std::size_t i = 0; i < xs.size(); ++i) {
			for (std::size_t j = i + 1; j < xs.size(); ++j) {
				alike.emplace(xs[i], xs[j]);
			}
		}
	}
	for (int x = 0; x < n; ++x) {
		for (int y = x + 1; y < n; ++y) {
			Permutation swap = codes::identity(n);
			std::swap(swap[static_cast<std::size_t>(x)],
			          swap[static_cast<std::size_t>(y)]);
			if (is_automorphism(g, swap)) {
				swaps.emplace(x, y);
			}
		}
	}
	CHECK(alike == swaps);
}

} // namespace

TEST_CASE("exactly the first way meets the conditions") {
	std::mt19937 rng(18);
	for (int i = 0; i < 300; ++i) {
		check(itgm_test::random_graph(rng, 6, 6), rng);
	}
	check(undirected(6, {{0, 1}, {0, 2}, {0, 3}, {0, 4}, {0, 5}}), rng);
	check(undirected(4, {{0, 1}, {0, 2}, {0, 3}, {1, 2}, {1, 3}, {2, 3}}), rng);
	check(undirected(6, {{0, 1}, {1, 2}, {2, 3}, {3, 4}, {4, 5}, {0, 5}}), rng);
	check(undirected(7, {{0, 1}, {1, 2}, {0, 3}, {3, 4}, {0, 5}, {5, 6}}), rng);
	check(undirected(6, {{0, 1}, {2, 3}, {4, 5}}), rng);
	check(undirected(5, {{0, 1, 2}, {2, 3, 4}}), rng);
	check(Graph(5), rng);
}

TEST_CASE("a large star has a short list of conditions") {
	std::vector<IntSet> edges;
	std::vector<std::pair<int, int>> expected;
	for (int x = 1; x < 200; ++x) {
		edges.push_back({0, x});
		if (x > 1) {
			expected.emplace_back(x - 1, x);
		}
	}
	CHECK(first_way(undirected(200, edges)) == expected);
}

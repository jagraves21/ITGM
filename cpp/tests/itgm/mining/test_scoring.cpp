// Tests for cpp/src/itgm/mining/scoring.cpp
#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/length.hpp"
#include "itgm/mining/scoring.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::shared;
using itgm_test::undirected;

namespace {

// The most of the sets from the i-th on that share no vertex with used.
std::size_t most_disjoint(const std::vector<IntSet>& sets, std::size_t i = 0,
                          const std::set<int>& used = {}) {
	if (i == sets.size()) {
		return 0;
	}
	std::size_t best = most_disjoint(sets, i + 1, used);
	auto more = used;
	for (int v : sets[i]) {
		if (!more.insert(v).second) {
			return best;
		}
	}
	return std::max(best, 1 + most_disjoint(sets, i + 1, more));
}

// A pattern with one edge whose instances have these vertex sets, all of one size.
bool has(const std::vector<IntSet>& sets, std::size_t minimum) {
	int n = 0;
	std::vector<int> numbers;
	for (std::size_t i = 0; i < sets.size(); ++i) {
		n = std::max(n, sets[i].back() + 1);
		numbers.insert(numbers.end(), sets[i].begin(), sets[i].end());
		numbers.push_back(static_cast<int>(i));
	}
	const int width = static_cast<int>(sets[0].size());
	IntSet ends(sets[0].size());
	std::iota(ends.begin(), ends.end(), 0);
	const InstanceList list(width, 1, numbers);
	return Scorer(shared(undirected(n, sets)))
	    .has_disjoint(undirected(width, {ends}), list, minimum);
}

} // namespace

TEST_CASE("names") {
	for (SelectBy s : selections) {
		CHECK(selection_from_name(selection_name(s)) == s);
	}
	CHECK(itgm_test::mining_error([] { selection_from_name("best"); }) ==
	      "unknown selection 'best'; expected one of 'two-stage', 'greedy', 'swaps', "
	      "'exact', 'auto'");
}

TEST_CASE("a minimum of disjoint instances") {
	std::mt19937 rng(4);
	for (int tried = 0; tried < 400; ++tried) {
		const std::size_t size = 1 + rng() % 3;
		std::vector<IntSet> sets;
		for (std::size_t i = 0; i <= rng() % 8; ++i) {
			std::set<int> x;
			while (x.size() < size) {
				x.insert(static_cast<int>(rng() % 8));
			}
			sets.emplace_back(x.begin(), x.end());
		}
		const std::size_t most = most_disjoint(sets);
		for (std::size_t minimum = 1; minimum <= 4; ++minimum) {
			CHECK(has(sets, minimum) == (most >= minimum));
		}
	}
}

TEST_CASE("every pair meets without a common vertex") {
	std::vector<IntSet> lines{{0, 1, 2}, {0, 3, 4}, {0, 5, 6}, {1, 3, 5},
	                          {1, 4, 6}, {2, 3, 6}, {2, 4, 5}}; // the Fano plane
	CHECK_FALSE(has(lines, 2));
	lines.push_back({1, 2, 3});
	lines.push_back({4, 5, 6});
	CHECK(has(lines, 2));
	// More sets than one word of bits holds: 126 of them, the last disjoint from one.
	std::vector<IntSet> many;
	for (int a = 0; a < 9; ++a) {
		for (int b = a + 1; b < 9; ++b) {
			for (int c = b + 1; c < 9; ++c) {
				for (int d = c + 1; d < 9; ++d) {
					for (int e = d + 1; e < 9; ++e) {
						many.push_back({a, b, c, d, e});
					}
				}
			}
		}
	}
	CHECK(many.size() == 126);
	CHECK_FALSE(has(many, 2));
	many.push_back({9, 10, 11, 12, 13});
	CHECK(has(many, 2));
}

TEST_CASE("an unsettled minimum keeps the pattern") {
	const auto data = shared(itgm_test::complete(7)); // 3 disjoint edges, and no more
	const auto edge = Extender(data).single_edges().at(0);
	const Scorer scorer(data);
	CHECK(scorer.has_disjoint(*edge.graph, *edge.instances, 3));
	CHECK_FALSE(scorer.has_disjoint(*edge.graph, *edge.instances, 4));
	CHECK(scorer.has_disjoint(*edge.graph, *edge.instances, 4, 0));
	CHECK_FALSE(scorer.has_disjoint(*edge.graph, InstanceList(2, 1), 1));
}

TEST_CASE("lengths are those of mdl_score") {
	const auto data =
	    shared(undirected(7, {{0, 1}, {1, 2}, {3, 4}, {4, 5}, {5, 6}, {0, 3}}));
	const auto edge = Extender(data).single_edges().at(0);
	for (compression::Mode mode : compression::modes) {
		for (SelectBy by : selections) {
			const Scorer scorer(data, mode, std::nullopt, {}, false, by);
			CHECK(scorer.two_stage() == (by == SelectBy::two_stage));
			const auto chosen = scorer.select(*edge.graph, *edge.instances);
			CHECK((chosen.method == compression::Method::greedy) ==
			      (by == SelectBy::two_stage || by == SelectBy::greedy));
			compression::LengthOptions options;
			options.mode = mode;
			const auto score =
			    compression::mdl_score(*data, *edge.graph, chosen.instances, options);
			CHECK(score.uncompressed == scorer.uncompressed());
			CHECK(score.pattern == scorer.pattern_length(*edge.graph));
			CHECK(score.data == chosen.length);
		}
		const Scorer scorer(data, mode, std::nullopt, {}, true);
		CHECK(
		    itgm_test::close(scorer.uncompressed(), codes::theoretical_length(*data)));
	}
}

// Tests for cpp/src/itgm/mining/bound.cpp, and for branch and bound searches
#include <algorithm>
#include <filesystem>

#include "itgm/mining/bound.hpp"
#include "itgm/mining/miner.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::complete;
using itgm_test::cycle;
using itgm_test::mining_error;
using itgm_test::undirected;

namespace {

// Some rings with a tail between them.
Graph rings(int count) {
	std::vector<IntSet> pairs;
	for (int i = 0; i < count; ++i) {
		for (int v = 0; v < 6; ++v) {
			pairs.push_back({6 * i + v, 6 * i + (v + 1) % 6});
		}
		pairs.push_back({6 * i, 6 * i + 6});
	}
	for (int v = 0; v < 6; ++v) {
		pairs.push_back({6 * count + v, 6 * count + v + 1});
	}
	return undirected(6 * count + 7, pairs);
}

Settings bounded(int max_size) {
	Settings s;
	s.search = SearchBy::branch_and_bound;
	s.max_size = max_size;
	return s;
}

std::string data_error(const Dataset& data) {
	return mining_error([&] { mine(data, bounded(3)); });
}

} // namespace

TEST_CASE("branch and bound finds what the full search finds") {
	for (const Graph& data : {rings(5), complete(6), cycle(3), cycle(12)}) {
		for (int top_k : {1, 4}) {
			for (bool theoretical : {false, true}) {
				Settings s = bounded(5);
				s.top_k = top_k;
				s.theoretical = theoretical;
				s.min_instances = 1;
				s.selection = SelectBy::auto_;
				const MiningResult some = mine(data, s);
				s.search = SearchBy::breadth_first;
				const MiningResult all = mine(data, s);
				CHECK(some.complete);
				CHECK(some.exhaustive());
				REQUIRE(some.patterns.size() == all.patterns.size());
				for (std::size_t i = 0; i < all.patterns.size(); ++i) {
					CHECK(some.patterns[i].mdl() == all.patterns[i].mdl());
					CHECK(some.patterns[i].instances == all.patterns[i].instances);
				}
			}
		}
	}
}

TEST_CASE("branch and bound leaves out patterns") {
	Settings s = bounded(6);
	s.top_k = 1;
	const MiningResult some = mine(rings(8), s);
	s.search = SearchBy::breadth_first;
	const MiningResult all = mine(rings(8), s);
	CHECK(some.sizes.back().patterns < all.sizes.back().patterns);
}

TEST_CASE("a star has nothing larger") {
	const MiningResult result = mine(itgm_test::star(3), bounded(9));
	CHECK(result.complete);
	CHECK(result.stopped.find("no larger pattern can be among the best") !=
	      std::string::npos);
}

TEST_CASE("the most edges inside") {
	// A triangle with a path of two edges.
	const Neighbors near = {{1, 2}, {0, 2}, {0, 1, 3}, {2, 4}, {3}};
	const auto most = inner_edges(near, 4);
	CHECK(most[2] == std::vector<int>{1, 1, 1, 1, 1});
	CHECK(most[3] == std::vector<int>{3, 3, 3, 2, 2});
	CHECK(most[4] == std::vector<int>{4, 4, 4, 4, 3});
}

TEST_CASE("the most frequent vertices") {
	CHECK(hubs({0, 1, 2, 1, 3, 4, 1, 5, 6, 3, 5, 0}, 3, 7) ==
	      std::vector<int>{1, 1, 1, 0});
	CHECK(hubs({}, 3, 7).empty());
}

TEST_CASE("a threshold") {
	Bound bound(rings(4), 3);
	const std::vector<int> rows = {0, 1, 6, 7, 12, 13};
	CHECK(bound.allows(2, 1, rows));
	bound.set_threshold(1);
	CHECK_FALSE(bound.allows(2, 1, rows));
	CHECK_FALSE(bound.allows(2, 1, rows, true));
}

TEST_CASE("data that branch and bound cannot handle") {
	const std::string start = "a branch-and-bound search cannot handle ";
	CHECK(data_error(Dataset({cycle(3), cycle(4)})) ==
	      start + "a collection of graphs");
	CHECK(data_error(Graph(2, {Edge::directed({0}, {1})})) == start + "directed edges");
	CHECK(data_error(undirected(3, {{0, 1, 2}})) == start + "hyperedges");
	CHECK(data_error(undirected(2, {{0}, {0, 1}})) == start + "loops");
	CHECK(data_error(undirected(2, {{0, 1}, {0, 1}})) == start + "parallel edges");
}

TEST_CASE("settings that branch and bound cannot have") {
	const std::string start = "a branch-and-bound search ";
	const Graph data = cycle(5);
	Settings s = bounded(3);
	s.max_size.reset();
	CHECK(mining_error([&] { mine(data, s); }) == start + "needs a max_size");
	s = bounded(3);
	s.mode = compression::Mode::collapsing;
	CHECK(mining_error([&] { mine(data, s); }) == start + "needs the lossless mode");
	s = bounded(3);
	s.extension_graph = true;
	CHECK(mining_error([&] { mine(data, s); }) ==
	      start + "cannot have extension_graph");
	s = bounded(3);
	Hooks hooks;
	hooks.filter = [](const Candidate&) { return Verdict::keep; };
	CHECK(mining_error([&] { mine(data, s, hooks); }) == start + "cannot have filter");
	const auto folder = std::filesystem::temp_directory_path() / "itgm-no-such-folder";
	CHECK(mining_error([&] { mine(data, s, {}, folder.string()); }) ==
	      start + "cannot have an output folder");
	CHECK_FALSE(std::filesystem::exists(folder));
}

TEST_CASE("the name of branch and bound") {
	CHECK(search_from_name("branch-and-bound") == SearchBy::branch_and_bound);
	Settings s = bounded(3);
	s.graph_type = cycle(3).minimal_type();
	const auto values = s.values();
	CHECK(std::find(values.begin(), values.end(),
	                std::pair<std::string, std::string>(
	                    "search", "branch-and-bound")) != values.end());
	for (SearchBy offered : searches) {
		CHECK(offered != SearchBy::branch_and_bound);
	}
}

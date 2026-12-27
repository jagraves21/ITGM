// Tests for cpp/src/itgm/mining/initial.cpp, and for searches from initial patterns
#include <algorithm>
#include <map>
#include <optional>
#include <random>
#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/mining/initial.hpp"
#include "itgm/mining/saved.hpp"

#include "folder_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::check_same;
using itgm_test::complete;
using itgm_test::contents;
using itgm_test::cycle;
using itgm_test::has;
using itgm_test::mining_error;
using itgm_test::star;
using itgm_test::TempFolder;
using itgm_test::undirected;

namespace {

constexpr SearchBy every_search[] = {SearchBy::breadth_first, SearchBy::beam,
                                     SearchBy::best_first, SearchBy::depth_first,
                                     SearchBy::random};

Graph path(int n) {
	std::vector<IntSet> edges;
	for (int i = 0; i + 1 < n; ++i) {
		edges.push_back({i, i + 1});
	}
	return undirected(n, edges);
}

// Whether part occurs in whole.
bool contains(const Graph& whole, const Graph& part) {
	try {
		return !compression::find_instances(whole, part).empty();
	} catch (const CompressionError&) {
		return false; // whole has no edges or labels of that kind
	}
}

// Each pattern with its instances and its score.
using Named = std::map<std::string, std::pair<std::vector<std::string>, double>>;

Named named(const MiningResult& result) {
	Named out;
	for (const MinedPattern& p : result.extension_graph->patterns) {
		std::vector<std::string> instances;
		for (const auto& x : result.instances.at(p.id)->instances()) {
			auto vertices = x.vertices;
			auto edges = x.edges;
			std::sort(vertices.begin(), vertices.end());
			std::sort(edges.begin(), edges.end());
			instances.push_back(
			    itgm_test::line_of(compression::Instance(vertices, edges)));
		}
		std::sort(instances.begin(), instances.end());
		const auto name = codes::canonical_graph(*p.graph).repr();
		CHECK(out.emplace(name, std::pair(instances, p.mdl())).second);
	}
	return out;
}

} // namespace

TEST_CASE("a search from initial patterns finds what contains one of them") {
	std::mt19937 rng(7);
	int smaller = 0;
	for (int tried = 0; tried < 60; ++tried) {
		const Graph data = itgm_test::random_graph(rng, 6, 7);
		CAPTURE(data.repr());
		Settings s;
		s.max_size = 3;
		s.min_instances = 1 + tried % 2;
		s.extension_graph = true;
		s.save_instances = SaveInstances::all;
		s.duplicates = duplicate_checks[tried % 6];
		s.automorphisms = automorphism_sources[tried % 2];
		const auto full = mine(data, s);
		const auto& patterns = full.extension_graph->patterns;
		if (patterns.empty()) {
			continue;
		}
		for (std::size_t i = 0; i < 2; ++i) {
			s.initial_patterns.push_back(*patterns[rng() % patterns.size()].graph);
		}
		Named expected;
		const Named all = named(full);
		for (const MinedPattern& p : patterns) {
			if (contains(*p.graph, s.initial_patterns[0]) ||
			    contains(*p.graph, s.initial_patterns[1])) {
				const auto name = codes::canonical_graph(*p.graph).repr();
				expected[name] = all.at(name);
			}
		}
		smaller += expected.size() < all.size();
		for (SearchBy search : every_search) {
			if (search == SearchBy::beam) {
				continue; // it does not extend every pattern
			}
			s.search = search;
			const auto result = mine(data, s);
			CHECK(result.complete);
			CHECK(named(result) == expected);
		}
	}
	CHECK(smaller > 10);
}

TEST_CASE("a search from initial patterns can be stopped and resumed") {
	const TempFolder folder("initial");
	int i = 0;
	for (SearchBy search : every_search) {
		for (int after = 1; after < 8; ++after) {
			CAPTURE(after);
			Settings s;
			s.max_size = 4;
			s.min_instances = 1;
			s.search = search;
			s.initial_patterns = {cycle(3), star(3), star(2)};
			const auto whole = mine(complete(6), s);
			CHECK(whole.sizes[2].patterns == 1);
			CHECK(whole.sizes[3].patterns == 3);

			int left = after;
			Hooks hooks;
			hooks.watch = [&](const Status& status) {
				if (--left == 0) {
					status.stop();
				}
			};
			const auto run = folder / std::to_string(++i);
			const auto part = mine(complete(6), s, hooks, run);
			CHECK(check_run(run).empty());
			CHECK(Run(run).settings().initial_patterns == s.initial_patterns);
			if (!part.complete) {
				const auto again = resume(run);
				CHECK(again.complete);
				CHECK(again.sizes == whole.sizes);
			}
			CHECK(check_run(run).empty());
		}
	}
}

TEST_CASE("no initial pattern has enough instances") {
	const Graph data = undirected(6, {{0, 1}, {1, 2}, {0, 2}, {3, 4}});
	for (SearchBy search : every_search) {
		for (const Graph& pattern : {cycle(3), cycle(4)}) {
			Settings s;
			s.search = search;
			s.initial_patterns = {pattern};
			const auto result = mine(data, s);
			CHECK(result.complete);
			CHECK(result.patterns.empty());
			CHECK(result.stopped == "no initial pattern has enough instances");
		}
	}
}

TEST_CASE("bad initial patterns") {
	const auto error = [](std::vector<Graph> patterns) {
		Settings s;
		s.max_size = 4;
		s.initial_patterns = std::move(patterns);
		return mining_error([&] { mine(complete(5), s); });
	};
	CHECK(error({cycle(4)}) == "no error");
	CHECK(error({Graph(2)}) == "the initial pattern must be connected");
	CHECK(error({cycle(3), Graph(2)}) == "initial pattern 1 must be connected");
	CHECK(error({cycle(5)}) ==
	      "an initial pattern has size 5, so max_size must be at least that, got 4");
	CHECK(has(error({Graph(2, {Edge::directed({0}, {1})})}),
	          "the initial pattern does not fit the data: "));
}

TEST_CASE("the initial patterns of a run") {
	const TempFolder folder("initial_files");
	Settings s;
	s.min_instances = 1;
	s.max_size = 9;
	s.initial_patterns = {cycle(9)};
	mine(cycle(9), s, {}, folder / "run");
	save_result(mine(cycle(9), s), folder / "saved");
	CHECK(contents(folder / "run") == contents(folder / "saved"));
	itgm_test::swap_text(folder / "run/initial.itgm", "u 0 1", "u 0 2");
	const auto problems = check_run(folder / "run");
	REQUIRE(problems.size() == 1);
	CHECK(has(problems[0], "initial.itgm or the settings in run.txt changed"));
}

TEST_CASE("connected graphs and sizes") {
	CHECK(is_connected(Graph(1)));
	CHECK(is_connected(star(5)));
	CHECK(is_connected(undirected(3, {{0, 1, 2}})));
	CHECK_FALSE(is_connected(Graph(2)));
	CHECK_FALSE(is_connected(undirected(5, {{0, 1}, {1, 2}, {3, 4}})));
	CHECK(pattern_size(Graph(1)) == 0);
	CHECK(pattern_size(path(4)) == 3);
	const Graph labeled = itgm_test::graph_from(
	    "itgm graph 1\nalphabets 2 3 0\ngraph 2\nv 0 0 1\nv 1 1\nu 0 1 : 0 1 2\n");
	CHECK(pattern_size(labeled) == 4);
}

TEST_CASE("instances of a size are kept until they are let go") {
	const Extender extender(itgm_test::shared(cycle(6)));
	InitialPatterns patterns({path(3), path(2), path(3), cycle(4)});
	CHECK(patterns.largest() == 4);
	CHECK(patterns.of_size(extender, 0).empty());
	REQUIRE(patterns.of_size(extender, 2).size() == 1); // the other one is the same
	CHECK(patterns.of_size(extender, 2)[0].instances->size() == 6);
	CHECK(patterns.of_size(extender, 4).empty()); // it occurs nowhere
	patterns.forget(2);
	CHECK(patterns.of_size(extender, 2).size() == 1);
	CHECK(InitialPatterns({}).empty());
	CHECK(InitialPatterns({}).largest() == -1);
}

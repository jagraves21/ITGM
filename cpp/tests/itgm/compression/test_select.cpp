// Tests for cpp/src/itgm/compression/select.cpp and detail/{candidates,exact}.cpp
#include <doctest/doctest.h>

#include "itgm/compression/detail/exact.hpp"
#include "itgm/compression/select.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::compression_error;
using itgm_test::contains_text;
using itgm_test::undirected;

namespace {

const Graph triangle = undirected(3, {{0, 1}, {1, 2}, {0, 2}});

// Separate copies of the complete graph on 4 vertices.
Graph groups(int count) {
	std::vector<IntSet> edges;
	for (int g = 0; g < count; ++g) {
		for (int a = 0; a < 4; ++a) {
			for (int b = a + 1; b < 4; ++b) {
				edges.push_back({4 * g + a, 4 * g + b});
			}
		}
	}
	return undirected(4 * count, edges);
}

} // namespace

TEST_CASE("names") {
	for (Method m : methods) {
		CHECK(method_from_name(method_name(m)) == m);
	}
	for (Objective o : objectives) {
		CHECK(objective_from_name(objective_name(o)) == o);
	}
	CHECK(compression_error([] { method_from_name("best"); }) ==
	      "unknown method 'best'; expected one of 'greedy', 'swaps', 'exact', 'auto'");
	CHECK(compression_error([] { objective_from_name("most"); }) ==
	      "unknown objective 'most'; expected one of 'length', 'size'");
}

TEST_CASE("selections match the shared vectors, step for step") {
	const auto file = itgm_test::load_vectors("compression/selection.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		const auto example = itgm_test::case_of(c, "candidates");
		const auto& d = example.data;
		const auto& h = example.pattern;
		const auto& candidates = example.instances;
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("pattern").get<std::string>());
		for (const auto& run : c.at("runs")) {
			SelectOptions options;
			options.mode = mode_from_name(run.at("mode"));
			options.objective = objective_from_name(run.at("objective"));
			options.theoretical = c.at("theoretical");
			CAPTURE(mode_name(options.mode));
			CAPTURE(objective_name(options.objective));
			const auto check = [&](Method method, std::optional<std::uint64_t> limit) {
				options.method = method;
				options.limit = limit;
				const Selection got = select_instances(d, h, candidates, options);
				CAPTURE(method_name(got.method));
				const auto& expected = run.at(method_name(got.method));
				CHECK(got.instances ==
				      itgm_test::instances_from(expected.at("instances")));
				CHECK(itgm_test::close(got.length, expected.at("length")));
				CHECK(got.optimal == (got.method == Method::exact));
				return got.method;
			};
			const std::uint64_t steps = run.at("steps");
			CHECK(check(Method::greedy, std::nullopt) == Method::greedy);
			CHECK(check(Method::swaps, std::nullopt) == Method::swaps);
			CHECK(check(Method::exact, steps) == Method::exact);
			CHECK(check(Method::auto_, steps) == Method::exact);
			CHECK(check(Method::auto_, steps - 1) == Method::swaps);
			options.method = Method::exact;
			CHECK(compression_error([&] {
				      select_instances(d, h, candidates, options);
			      }) == run.at("error").get<std::string>());
		}
	}
}

TEST_CASE("the exact search finds the best of every set") {
	std::mt19937 rng(6);
	int checked = 0;
	while (checked < 60) {
		const auto example = itgm_test::random_compression_case(rng, 8, 9);
		const auto& d = example.data;
		const auto& h = example.pattern;
		std::vector<Instance> found = find_instances(d, h);
		if (found.size() < 2 || found.size() > 9) {
			continue;
		}
		++checked;
		SelectOptions options;
		options.theoretical = checked % 2 == 0;
		for (Mode mode : {Mode::non_collapsing, Mode::lossless}) {
			options.mode = mode;
			for (Objective objective : objectives) {
				options.objective = objective;
				options.method = Method::exact;
				std::optional<compression::detail::SetScore> best;
				compression::detail::enumerate_sets(
				    found, d.num_vertices(), 100000, [&](const std::vector<int>& set) {
					    std::vector<Instance> chosen;
					    for (int i : set) {
						    chosen.push_back(found[static_cast<std::size_t>(i)]);
					    }
					    const double length =
					        options.theoretical
						        ? theoretical_compressed_length(d, h, chosen, options)
						        : static_cast<double>(
					                  compressed_length(d, h, chosen, options));
					    const auto score = compression::detail::score(
					        objective, static_cast<std::int64_t>(set.size()), length);
					    if (!best || score < *best) {
						    best = score;
					    }
				    });
				const Selection s = select_instances(d, h, found, options);
				const auto got = compression::detail::score(
				    objective, static_cast<std::int64_t>(s.instances.size()), s.length);
				CHECK(got.first == doctest::Approx(best->first));
				CHECK(got.second == doctest::Approx(best->second));
			}
		}
	}
}

TEST_CASE("order and repeats do not matter") {
	const Graph d = groups(5);
	auto found = find_instances(d, triangle);
	const Selection s = select_instances(d, triangle, found);
	std::reverse(found.begin(), found.end());
	found.push_back(found.front());
	found.emplace_back(std::vector<int>{1, 2, 0}, std::vector<int>{3, 1, 0});
	const Selection again = select_instances(d, triangle, found);
	CHECK(again.instances == s.instances);
	CHECK(again.length == s.length);
}

TEST_CASE("separate groups are solved quickly") {
	const Graph d = groups(300);
	SelectOptions options;
	options.method = Method::exact;
	const Selection s =
	    select_instances(d, triangle, find_instances(d, triangle), options);
	CHECK(s.instances.size() == 300);
	CHECK(s.optimal);
}

TEST_CASE("many disjoint instances in the measured modes") {
	std::vector<IntSet> edges;
	for (int i = 0; i < 1500; ++i) {
		edges.push_back({2 * i, 2 * i + 1});
	}
	const Graph d = undirected(3000, edges);
	const Graph h = undirected(2, {{0, 1}});
	for (Mode mode : {Mode::collapsing, Mode::lossless_ports}) {
		SelectOptions options;
		options.mode = mode;
		options.limit = 2000 * steps_per_set;
		const Selection s = select_instances(d, h, find_instances(d, h), options);
		CHECK(s.method == Method::swaps);
		CHECK(s.instances.size() == 1500);
	}
}

TEST_CASE("sets come in depth-first order") {
	const std::vector<Instance> instances = {Instance({0}), Instance({1}),
	                                         Instance({0, 2}), Instance({3})};
	const std::vector<std::vector<int>> expected = {{},     {0}, {0, 1}, {0, 1, 3},
	                                                {0, 3}, {1}, {1, 2}, {1, 2, 3},
	                                                {1, 3}, {2}, {2, 3}, {3}};
	std::vector<std::vector<int>> sets;
	const auto keep = [&](const std::vector<int>& set) { sets.push_back(set); };
	compression::detail::enumerate_sets(instances, 4, expected.size(), keep);
	CHECK(sets == expected);
	CHECK_THROWS_AS(
	    compression::detail::enumerate_sets(instances, 4, expected.size() - 1, keep),
	    compression::detail::LimitReached);
}

TEST_CASE("no candidates") {
	const Graph d = groups(2);
	for (Mode mode : modes) {
		for (Method method : methods) {
			SelectOptions options;
			options.mode = mode;
			options.method = method;
			const Selection s = select_instances(d, triangle, {}, options);
			CHECK(s.instances.empty());
			CHECK(s.length ==
			      static_cast<double>(compressed_length(d, triangle, {}, options)));
		}
	}
}

TEST_CASE("a bad candidate is named") {
	const Graph d = groups(2);
	auto found = find_instances(d, triangle);
	found[2].edges = found[1].edges;
	CHECK(
	    contains_text(compression_error([&] { select_instances(d, triangle, found); }),
		              "candidate 2: instance 0"));
}

// Tests for cpp/src/itgm/compression/find.cpp
#include <doctest/doctest.h>

#include <set>

#include "itgm/compression/find.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::compression_error;
using itgm_test::contains_text;
using itgm_test::undirected;

namespace {

bool multi_labeled(const Graph& g) {
	const GraphType t = g.minimal_type();
	return std::any_of(std::begin(parts), std::end(parts),
	                   [&](Part p) { return t.labeling(p) == Labeling::multi; });
}

using Elements = std::pair<std::set<int>, std::set<int>>;

Elements elements(const Instance& x) {
	return {{x.vertices.begin(), x.vertices.end()}, {x.edges.begin(), x.edges.end()}};
}

// What find_instances must return, by trying every map of vertices and edges.
std::vector<Instance> brute_force(const Graph& data, const Graph& pattern) {
	std::vector<Instance> found;
	std::set<Elements> seen;
	const bool every_way = multi_labeled(data);
	const auto p = static_cast<std::size_t>(pattern.num_vertices());
	const std::size_t size = p + pattern.num_edges();
	std::vector<int> choice;
	const auto extend = [&](const auto& self) -> void {
		if (choice.size() == size) {
			const auto middle = choice.begin() + static_cast<std::ptrdiff_t>(p);
			const Instance x({choice.begin(), middle}, {middle, choice.end()});
			const std::string error = compression_error(
			    [&] { check_instances(data, pattern, {x}, data.minimal_type()); });
			// The maps come in order, so the first way comes first.
			if (error == "no error" && (every_way || seen.insert(elements(x)).second)) {
				found.push_back(x);
			}
			return;
		}
		const int most = choice.size() < p ? data.num_vertices()
		                                   : static_cast<int>(data.num_edges());
		for (int i = 0; i < most; ++i) {
			choice.push_back(i);
			self(self);
			choice.pop_back();
		}
	};
	extend(extend);
	return found;
}

} // namespace

TEST_CASE("instances match the shared vectors") {
	const auto file = itgm_test::load_vectors("compression/instances.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		const auto example = itgm_test::case_of(c, "planted");
		const auto& d = example.data;
		const auto& h = example.pattern;
		const auto& planted = example.instances;
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("pattern").get<std::string>());
		const auto found = find_instances(d, h);
		CHECK(found == itgm_test::instances_from(c.at("found")));
		CHECK(count_distinct(found) == c.at("distinct").get<std::size_t>());
		CHECK(compression_error([&] { find_instances(d, h, found.size() - 1); }) ==
		      c.at("limit_error").get<std::string>());
		for (std::size_t i = 0; i < planted.size(); ++i) {
			const std::string expected = c.at("completed").at(i);
			Instance got;
			const std::string error = compression_error(
			    [&] { got = complete_instance(d, h, planted[i].vertices); });
			if (contains_text(expected, ":")) {
				CHECK(got == itgm_test::instance_from(expected));
			} else {
				CHECK(error == expected);
			}
		}
	}
}

TEST_CASE("the finder agrees with trying every map") {
	std::mt19937 rng(5);
	for (int i = 0; i < 300; ++i) {
		const auto example = itgm_test::random_compression_case(rng, 6, 6);
		const auto& d = example.data;
		const auto& h = example.pattern;
		if (h.num_vertices() <= 3) {
			CHECK(find_instances(d, h) == brute_force(d, h));
		}
	}
}

TEST_CASE("a very symmetric pattern is quick to find") {
	std::vector<IntSet> edges;
	for (int x = 1; x < 15; ++x) {
		edges.push_back({0, x});
	}
	const Graph star = undirected(15, edges);
	edges.resize(12);
	const auto found = find_instances(star, undirected(13, edges)); // 12! ways each
	CHECK(found.size() == 91);
	CHECK(std::all_of(found.begin(), found.end(), [](const Instance& x) {
		return std::is_sorted(x.vertices.begin(), x.vertices.end());
	}));
}

TEST_CASE("each loop of a pattern gets its own edge") {
	const Graph data = undirected(3, {{0, 1, 2}, {1}, {2}});
	const Graph pattern = undirected(3, {{0, 1, 2}, {0}, {1}});
	CHECK(find_instances(data, pattern) ==
	      std::vector<Instance>{Instance({1, 2, 0}, {0, 1, 2})});
}

TEST_CASE("a symmetric pattern is found once") {
	const Graph k4 = undirected(4, {{0, 1}, {0, 2}, {0, 3}, {1, 2}, {1, 3}, {2, 3}});
	const Graph triangle = undirected(3, {{0, 1}, {1, 2}, {0, 2}});
	const auto found = find_instances(k4, triangle);
	REQUIRE(found.size() == 4);
	CHECK(found[0].vertices == std::vector<int>{0, 1, 2});
	CHECK(found[3].vertices == std::vector<int>{1, 2, 3});
}

TEST_CASE("parallel edges are not permuted") {
	const Graph many = undirected(2, std::vector<IntSet>(12, IntSet{0, 1}));
	CHECK(find_instances(many, many).size() == 1);
	CHECK(complete_instance(many, many, {0, 1}).edges.back() == 11);
}

TEST_CASE("a pattern without edges, or with separate parts") {
	const Graph data = undirected(4, {{0, 1}, {2, 3}});
	CHECK(find_instances(data, Graph(1)).size() == 4);
	CHECK(find_instances(data, data) ==
	      std::vector<Instance>{Instance({0, 1, 2, 3}, {0, 1})});
}

TEST_CASE("a long pattern") {
	std::vector<Edge> edges;
	std::vector<IntSet> labels{{0}};
	for (int i = 0; i + 1 < 3000; ++i) {
		edges.push_back(Edge::undirected({i, i + 1}));
		labels.push_back({1});
	}
	const Graph path(3000, edges, labels);
	CHECK(find_instances(path, path).size() == 1);
}

TEST_CASE("limits and errors") {
	const Graph data = undirected(4, {{0, 1}, {1, 2}, {2, 3}});
	const Graph edge = undirected(2, {{0, 1}});
	CHECK(find_instances(data, edge, 3).size() == 3);
	CHECK(find_instances(data, edge, std::nullopt).size() == 3);
	CHECK(compression_error([&] { find_instances(data, edge, 2); }) ==
	      "the pattern has more than 2 instances");
	CHECK(contains_text(compression_error([&] {
		                    find_instances(edge, Graph(2, {Edge::directed({0}, {1})}));
	                    }),
	                    "does not fit the data type"));

	const Graph parallel = undirected(3, {{0, 1}, {0, 1}, {1, 2}});
	const auto complete = [&](const Graph& pattern, const std::vector<int>& vertices) {
		return compression_error(
		    [&] { complete_instance(parallel, pattern, vertices); });
	};
	CHECK(contains_text(complete(edge, {0, 1}), "more than one choice"));
	CHECK(contains_text(complete(edge, {0, 2}), "no edge of the data matches"));
	CHECK(contains_text(complete(edge, {0, 1, 2}), "3 vertices are given"));
	CHECK(contains_text(complete(undirected(2, {{0, 1}, {0, 1}}), {1, 2}),
	                    "too few parallel edges"));
}

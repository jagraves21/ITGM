// Tests for cpp/src/itgm/compression/instances.cpp
#include <doctest/doctest.h>

#include "itgm/compression/instances.hpp"
#include "itgm/compression/select.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::compression_error;
using itgm_test::contains_text;

TEST_CASE("an instance") {
	const Instance x({3, 1}, {0});
	CHECK(x.repr() == "Instance(vertices=[3, 1], edges=[0])");
	CHECK(x == Instance({3, 1}, {0}));
	CHECK(Instance({1, 3}, {5}) < x);
	CHECK_THROWS_AS(Instance({-1}), CompressionError);
	CHECK_THROWS_AS(Instance({1}, {-1}), CompressionError);
}

TEST_CASE("bad instances") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const auto& good = example.instances;
	const auto error = [&](std::vector<Instance> instances) {
		return compression_error(
		    [&] { check_instances(d, h, instances, d.minimal_type()); });
	};
	CHECK(error(good) == "no error");
	const std::pair<Instance, std::string> bad[] = {
	    {Instance({0, 1, 2}, {1, 2, 3, 4}), "maps 3 vertices"},
	    {Instance({0, 1, 2, 3}, {1, 2, 3}), "maps 3 edges"},
	    {Instance({0, 1, 2, 30}, {1, 2, 3, 4}), "no vertex 30"},
	    {Instance({0, 1, 2, 3}, {1, 2, 3, 40}), "no edge 40"},
	    {Instance({0, 1, 2, 0}, {1, 2, 3, 4}), "twice"},
	    {Instance({0, 1, 2, 3}, {1, 1, 3, 4}), "uses an edge twice"},
	    {Instance({0, 2, 1, 3}, {2, 1, 4, 3}), "does not match the labels"},
	    {Instance({0, 1, 2, 3}, {2, 1, 3, 4}), "not the image of pattern edge 0"},
	    {Instance({0, 1, 2, 3}, {0, 2, 3, 4}), "not the image of pattern edge 0"},
	};
	for (const auto& [instance, message] : bad) {
		const std::string text = message;
		CAPTURE(text);
		CHECK(contains_text(error({instance}), text));
	}
	// The third instance shares c and d with the first.
	const Instance other({4, 5, 2, 3}, {6, 5, 7, 4});
	CHECK(error({good[1], other}) == "no error");
	CHECK(contains_text(error({good[0], other}), "instances 0 and 1"));
}

TEST_CASE("check_shapes finds numbers outside the data") {
	const itgm_test::Case c = itgm_test::thesis_case();
	const Graph& d = c.data;
	const Graph& h = c.pattern;
	check_shapes(d, h, c.instances);
	const auto error = [&](const Instance& x) {
		return itgm_test::compression_error([&] { check_shapes(d, h, {x}); });
	};
	CHECK(error(Instance({0, 1}, {1, 2, 3, 4})) ==
	      "instance 0 maps 2 vertices, but the pattern has 4");
	CHECK(error(Instance({0, 1, 2, 3}, {1})) ==
	      "instance 0 maps 1 edges, but the pattern has 4");
	CHECK(error(Instance({0, 1, 2, 99}, {1, 2, 3, 4})) ==
	      "instance 0: no vertex 99 in the data");
	CHECK(error(Instance({0, 1, 2, 3}, {1, 2, 3, 99})) ==
	      "instance 0: no edge 99 in the data");
	Instance negative;
	negative.vertices = {0, 1, 2, -1};
	negative.edges = {1, 2, 3, 4};
	CHECK(error(negative) == "instance vertices must be ints >= 0, got -1");
	// The functions with a check option call it without that option too.
	LengthOptions options;
	options.check = false;
	const Instance bad({0, 1, 2, 99}, {1, 2, 3, 4});
	CHECK(itgm_test::compression_error([&] {
		      compressed_length(d, h, {bad}, options);
	      }) == "instance 0: no vertex 99 in the data");
	SelectOptions select;
	select.check = false;
	CHECK(itgm_test::compression_error([&] {
		      select_instances(d, h, {bad}, select);
	      }) == "candidate 0: instance 0: no vertex 99 in the data");
}

TEST_CASE("multi-labeled elements may have more labels than the pattern's") {
	GraphType t;
	t.vertex_labeling = t.undirected_labeling = Labeling::multi;
	const Alphabets a(3, 3, 0);
	const Graph d(2, {Edge::undirected({0, 1}, {0, 2})},
	              std::vector<IntSet>{{0, 1}, {2}}, a);
	const Graph h(2, {Edge::undirected({0, 1}, {0})}, std::vector<IntSet>{{0}, {2}}, a);
	check_instances(d, h, {Instance({0, 1}, {0})}, t);
	CHECK(contains_text(
	    compression_error([&] { check_instances(d, h, {Instance({1, 0}, {0})}, t); }),
	    "vertex 1"));
}

TEST_CASE("bad patterns") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const auto error = [&](const Graph& pattern, const GraphType& t) {
		return compression_error([&] { check_pattern(pattern, d, t); });
	};
	CHECK(error(h, d.minimal_type()) == "no error");
	CHECK(contains_text(error(h, GraphType()), "does not fit"));
	const Graph big(1, {}, std::vector<IntSet>{{5}});
	CHECK(contains_text(error(big, d.minimal_type()), "alphabet"));
}

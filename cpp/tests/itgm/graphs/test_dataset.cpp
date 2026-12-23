// Tests for cpp/src/itgm/graphs/dataset.cpp
#include <doctest/doctest.h>

#include <string>

#include "itgm/errors.hpp"
#include "itgm/graphs/dataset.hpp"

using namespace itgm;

TEST_CASE("a single graph") {
	Dataset d(Graph(2, {Edge::undirected({0, 1})}));
	CHECK(d.is_single());
	CHECK(d.size() == 1);
	CHECK(d.minimal_type() == GraphType());
	d.validate(GraphType());
}

TEST_CASE("several graphs share alphabets and a minimal type") {
	Dataset d(std::vector<Graph>{Graph(2, {Edge::undirected({0, 1})}),
	                             Graph(2, {Edge::directed({0}, {1})})});
	CHECK_FALSE(d.is_single());
	CHECK(d.size() == 2);
	CHECK(d.minimal_type().directedness == Directedness::mixed);
	CHECK_THROWS_AS(d.validate(GraphType()), GraphTypeError);
	int count = 0;
	for (const Graph& g : d) {
		CHECK(g.num_vertices() == 2);
		++count;
	}
	CHECK(count == 2);
}

TEST_CASE("bad datasets") {
	auto message = [](auto make) {
		try {
			make();
		} catch (const GraphError& e) {
			return std::string(e.what());
		}
		return std::string("no error");
	};
	CHECK(message([] { Dataset(std::vector<Graph>{}); }) ==
	      "a dataset needs at least one graph");
	CHECK(message([] {
		      Dataset(std::vector<Graph>{Graph(1, {}, std::nullopt, Alphabets(1, 0, 0)),
			                             Graph(1)});
	      }) == "graph 1 has alphabets Alphabets(vertex=0, undirected=0, directed=0), "
	            "but graph 0 has Alphabets(vertex=1, undirected=0, directed=0)");
}

TEST_CASE("matching labels to another dataset's") {
	LabelMaps mine, theirs;
	mine.set(Part::vertex, LabelMap({"H", "C"}));
	mine.set(Part::undirected, LabelMap({"double"}));
	theirs.set(Part::vertex, LabelMap({"C", "H", "O"}));
	theirs.set(Part::undirected, LabelMap({"single", "double"}));
	const Dataset pattern(
	    Graph(2, {Edge::undirected({0, 1}, {0})}, std::vector<IntSet>{{0}, {1}}), mine);
	const Alphabets a(3, 2, 0);
	CHECK(match_labels(pattern, a, theirs) ==
	      std::vector<Graph>{Graph(2, {Edge::undirected({0, 1}, {1})},
	                               std::vector<IntSet>{{1}, {0}}, a)});
	// Without names on both sides, labels keep their numbers.
	CHECK(match_labels(pattern, a, {})[0].vertex_labels() ==
	      std::vector<IntSet>{{0}, {1}});

	LabelMaps fewer;
	fewer.set(Part::vertex, LabelMap({"H"}));
	CHECK_THROWS_WITH_AS(match_labels(pattern, a, fewer),
	                     "no vertex label named 'C' in the data", GraphError);
	CHECK_THROWS_WITH_AS(match_labels(pattern, Alphabets(1, 1, 0), {}),
	                     "vertex label 1 is outside the data's alphabet of size 1",
	                     GraphError);
}

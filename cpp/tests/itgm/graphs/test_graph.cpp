// Tests for cpp/src/itgm/graphs/graph.cpp
#include <doctest/doctest.h>

#include <unordered_set>

#include "itgm/errors.hpp"
#include "itgm/graphs/graph.hpp"

#include "support.hpp"

using namespace itgm;

namespace {

Graph mixed() {
	return Graph(3, {Edge::undirected({0, 1}), Edge::directed({1}, {2}, {0})},
	             std::nullopt, Alphabets(0, 0, 1));
}

} // namespace

TEST_CASE("a graph and its accessors") {
	Graph g = mixed();
	CHECK(g.num_vertices() == 3);
	CHECK(g.num_edges() == 2);
	CHECK(g.undirected_edges() == std::vector<int>{0});
	CHECK(g.directed_edges() == std::vector<int>{1});
	CHECK(g.incident_edges(1) == std::vector<int>{0, 1});
	CHECK(g.alphabets() == Alphabets(0, 0, 1));
	CHECK(g.vertex_labels() == std::vector<IntSet>(3));
	CHECK(g.repr() == "Graph(num_vertices=3, edges=[UndirectedEdge({0, 1}), "
	                  "DirectedEdge({1}, {2}, labels={0})])");
	GraphType t = g.minimal_type();
	CHECK(t.directedness == Directedness::mixed);
	CHECK(t.directed_labeling == Labeling::single);
	CHECK_FALSE(t.multi);
}

TEST_CASE("the alphabets default to the labels used") {
	Graph g(2, {Edge::undirected({0, 1}, {4})}, std::vector<IntSet>{{1}, {0}});
	CHECK(g.alphabets() == Alphabets(2, 5, 0));
	CHECK(g.minimal_type().vertex_labeling == Labeling::single);
	CHECK(g.minimal_type().undirected_labeling == Labeling::single);
}

TEST_CASE("bad graphs are rejected with Python's messages") {
	auto message = [](auto make) {
		try {
			make();
		} catch (const GraphError& e) {
			return std::string(e.what());
		}
		return std::string("no error");
	};
	CHECK(message([] { Graph(2, {Edge::undirected({0, 5})}); }) ==
	      "edge 0 uses vertex 5, but n = 2");
	CHECK(message([] { Graph(-1); }) == "a graph needs at least one vertex, got -1");
	CHECK(message([] {
		      Graph(2, {Edge::undirected({0}, {3})}, std::nullopt, Alphabets(0, 2, 0));
	      }) == "undirected label 3 is outside the alphabet of size 2");
	CHECK(message([] { Graph(2, {}, std::vector<IntSet>{{0}}); }) ==
	      "got labels for 1 vertices, expected 2");
	CHECK(message([] { Graph(2, {}, std::vector<IntSet>{{0}, {}}); }) ==
	      "vertex labels: some elements are labeled and others are not");
}

TEST_CASE("the counts of a graph") {
	using Sizes = std::vector<std::pair<std::uint64_t, std::uint64_t>>;
	const Graph g(3,
	              {Edge::undirected({0, 1}, {0}), Edge::undirected({2}, {0, 1}),
	               Edge::directed({0}, {1, 2})},
	              std::vector<IntSet>{{0}, {1}, {0, 2}});
	CHECK(g.total_plus() == 5);
	CHECK(g.total_minus() == 1);
	CHECK(g.label_sizes(Part::vertex) == Sizes{{1, 2}, {2, 1}});
	CHECK(g.label_sizes(Part::undirected) == Sizes{{1, 1}, {2, 1}});
	CHECK(g.label_sizes(Part::directed) == Sizes{{0, 1}});
}

TEST_CASE("a graph fits every type that its elements fit") {
	// validate accepts most graphs from their minimal type alone.
	const Graph plain(2, {Edge::undirected({0, 1})});
	GraphType t = GraphType::general();
	CHECK_THROWS_AS(plain.validate(t), GraphTypeError);
	t.set_labeling(Part::vertex, Labeling::none);
	CHECK_THROWS_AS(plain.validate(t), GraphTypeError);
	t.set_labeling(Part::undirected, Labeling::none);
	plain.validate(t); // no directed edges, so their labeling does not matter
}

TEST_CASE("viewing a graph as a larger type") {
	Graph g = mixed();
	CHECK(g.can_view_as(GraphType::general()));
	CHECK_FALSE(g.can_view_as(GraphType()));
	CHECK_THROWS_AS(g.as_type(GraphType()), GraphTypeError);
	Graph h = g.as_type(GraphType::general());
	CHECK(h.is_of_type(GraphType::general()));
	// Unlabeled elements get label 0 in a labeled type.
	CHECK(h.vertex_labels() == std::vector<IntSet>{{0}, {0}, {0}});
	h.validate(GraphType::general());
	CHECK_THROWS_AS(g.validate(GraphType()), GraphTypeError);

	// A graph with no edges views as any directedness.
	Graph empty(2);
	GraphType d;
	d.directedness = Directedness::directed;
	CHECK(empty.can_view_as(d));
}

TEST_CASE("equal graphs hash alike") {
	std::unordered_set<Graph> set{mixed(), mixed(), Graph(3)};
	CHECK(set.size() == 2);
	CHECK(mixed() == mixed());
	CHECK(mixed() != Graph(3));
}

TEST_CASE("the minimal type of each random graph matches Python") {
	const auto data = itgm_test::load_vectors("codes/random_graphs.json");
	for (const auto& c : data.at("graphs")) {
		Graph g = itgm_test::graph_of(c.at("graph"));
		CHECK(g.minimal_type() == itgm_test::type_of(c.at("minimal_type")));
	}
}

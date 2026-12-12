// Tests for cpp/src/itgm/graphs/builder.cpp
#include <doctest/doctest.h>

#include "itgm/errors.hpp"
#include "itgm/graphs/builder.hpp"

using namespace itgm;

TEST_CASE("building a graph step by step") {
	GraphBuilder b;
	CHECK(b.add_vertex() == 0);
	CHECK(b.add_vertices(2) == 1);
	CHECK(b.num_vertices() == 3);
	CHECK(b.add_edge({0, 1}) == 0);
	CHECK(b.add_arc({1}, {2}, {0}) == 1);
	CHECK(b.add_edge({2}) == 2);
	CHECK(b.num_edges() == 3);
	b.remove_edge(2);
	Graph g = b.build();
	CHECK(g == Graph(3, {Edge::undirected({0, 1}), Edge::directed({1}, {2}, {0})}));

	b.set_vertex_labels(0, {1});
	b.set_vertex_labels(1, {0});
	b.set_vertex_labels(2, {0});
	b.set_edge_labels(0, {2});
	Graph h = b.build();
	CHECK(h.vertex_labels() == std::vector<IntSet>{{1}, {0}, {0}});
	CHECK(h.edges()[0].labels() == IntSet{2});
	CHECK(GraphBuilder::from_graph(h).build() == h);
}

TEST_CASE("the builder checks vertices and edges") {
	GraphBuilder b;
	CHECK_THROWS_AS(b.add_edge({0}), GraphError);
	CHECK_THROWS_AS(b.remove_edge(0), GraphError);
	CHECK_THROWS_AS(b.set_vertex_labels(0, {}), GraphError);
	b.add_vertex();
	CHECK_THROWS_AS(b.add_arc({0}, {1}), GraphError);
}

TEST_CASE("fixed alphabets carry into the graph") {
	GraphBuilder b(Alphabets(0, 4, 0));
	b.add_vertices(2);
	b.add_edge({0, 1}, {1});
	CHECK(b.build().alphabets() == Alphabets(0, 4, 0));
}

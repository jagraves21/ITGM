// Tests for cpp/src/itgm/graphs/edges.cpp
#include <doctest/doctest.h>

#include "itgm/errors.hpp"
#include "itgm/graphs/edges.hpp"

using namespace itgm;

TEST_CASE("undirected edges") {
	Edge e = Edge::undirected({1, 0, 1}, {2});
	CHECK_FALSE(e.is_directed());
	CHECK(e.part() == Part::undirected);
	CHECK(e.vertices() == IntSet{0, 1});
	CHECK(e.plus() == IntSet{0, 1});
	CHECK(e.minus().empty());
	CHECK(e.labels() == IntSet{2});
	CHECK_FALSE(e.is_loop());
	CHECK_FALSE(e.is_hyper());
	CHECK(e.repr() == "UndirectedEdge({0, 1}, labels={2})");
	CHECK(Edge::undirected({3}).is_loop());
	CHECK(Edge::undirected({0, 1, 2}).is_hyper());
	CHECK_THROWS_AS(Edge::undirected({}), GraphError);
	CHECK_THROWS_AS(Edge::undirected({-1}), GraphError);
}

TEST_CASE("directed edges") {
	Edge e = Edge::directed({0}, {1, 2});
	CHECK(e.is_directed());
	CHECK(e.part() == Part::directed);
	CHECK(e.tail() == IntSet{0});
	CHECK(e.head() == IntSet{1, 2});
	CHECK(e.minus() == IntSet{0});
	CHECK(e.plus() == IntSet{1, 2});
	CHECK(e.all_vertices() == IntSet{0, 1, 2});
	CHECK(e.is_hyper());
	CHECK_FALSE(e.is_loop());
	CHECK(e.repr() == "DirectedEdge({0}, {1, 2})");
	CHECK(Edge::directed({0}, {0}).is_loop());
	CHECK(Edge::directed({0, 1}, {1}).is_loop());
	CHECK_THROWS_AS(Edge::directed({}, {1}), GraphError);
	CHECK_THROWS_AS(Edge::directed({0}, {}), GraphError);
}

TEST_CASE("comparing edges") {
	Edge a = Edge::undirected({0, 1});
	Edge b = Edge::undirected({0, 1}, {3});
	Edge c = Edge::directed({0}, {1});
	CHECK(a != b);
	CHECK(same_endpoints(a, b));
	CHECK_FALSE(same_endpoints(a, c));
	CHECK(a.with_labels({3}) == b);
	CHECK((a < b) != (b < a));
	CHECK((endpoints_less(a, c) || endpoints_less(c, a)));
}

TEST_CASE("edge ends") {
	CHECK(edge_ends(Edge::undirected({2, 0})) == Ends{{0, member}, {2, member}});
	CHECK(edge_ends(Edge::directed({3, 1}, {1, 0})) ==
	      Ends{{0, head}, {1, both}, {3, tail}});
}

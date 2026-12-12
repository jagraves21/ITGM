// Tests for cpp/src/itgm/codes/canonical.cpp
#include <doctest/doctest.h>

#include <random>

#include "itgm/codes/canonical.hpp"
#include "itgm/errors.hpp"

#include "support.hpp"

using namespace itgm;
using namespace itgm::codes;

TEST_CASE("form names") {
	CHECK(std::string(canonical_form_name(CanonicalForm::lexmin)) == "lexmin");
	CHECK(canonical_form_from_name("refined") == CanonicalForm::refined);
	CHECK_THROWS_AS(canonical_form_from_name("nauty"), CodeError);
}

TEST_CASE("relabel renames vertices and orders edges") {
	Graph g(3, {Edge::undirected({0, 1}), Edge::directed({1}, {2})});
	Graph h = relabel(g, {2, 1, 0}, {1, 0});
	CHECK(h == Graph(3, {Edge::directed({1}, {0}), Edge::undirected({1, 2})}));
}

TEST_CASE("canonical forms do not depend on how a graph is numbered") {
	std::mt19937 rng(7);
	for (int i = 0; i < 200; ++i) {
		Graph g = itgm_test::random_graph(rng, 6, 7);
		Graph h = itgm_test::shuffled(rng, g);
		CAPTURE(g.repr());
		CHECK(canonical_graph(g) == canonical_graph(h));
		CHECK(canonical_graph(g, CanonicalForm::lexmin) ==
		      canonical_graph(h, CanonicalForm::lexmin));
		CHECK(is_isomorphic(g, h));
		CHECK(is_isomorphic(g, canonical_graph(g)));
	}
}

TEST_CASE("non-isomorphic graphs") {
	Graph path(3, {Edge::undirected({0, 1}), Edge::undirected({1, 2})});
	Graph split(3, {Edge::undirected({0, 1}), Edge::undirected({0, 1})});
	Graph arcs(3, {Edge::directed({0}, {1}), Edge::directed({1}, {2})});
	Graph turned(3, {Edge::directed({0}, {1}), Edge::directed({2}, {1})});
	CHECK_FALSE(is_isomorphic(path, split));
	CHECK_FALSE(is_isomorphic(arcs, turned));
	CHECK_FALSE(is_isomorphic(path, Graph(4, path.edges())));
	Graph labeled(3, {Edge::undirected({0, 1}, {0}), Edge::undirected({1, 2}, {1})});
	Graph swapped(3, {Edge::undirected({0, 1}, {1}), Edge::undirected({1, 2}, {0})});
	Graph same(3, {Edge::undirected({0, 1}, {0}), Edge::undirected({0, 2}, {1})});
	CHECK(is_isomorphic(labeled, swapped));
	Graph other(3, {Edge::undirected({0, 1}, {0}), Edge::undirected({1, 2}, {0})},
	            std::nullopt, Alphabets(0, 2, 0));
	CHECK_FALSE(is_isomorphic(labeled, other));
	CHECK(is_isomorphic(labeled, same));
}

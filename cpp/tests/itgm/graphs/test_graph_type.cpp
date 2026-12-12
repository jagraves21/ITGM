// Tests for cpp/src/itgm/graphs/graph_type.cpp
#include <doctest/doctest.h>

#include "itgm/errors.hpp"
#include "itgm/graphs/graph_type.hpp"

using namespace itgm;

TEST_CASE("the default type is the simple graph") {
	GraphType t;
	CHECK(t == GraphType::simple());
	CHECK(
	    t.repr() ==
	    "GraphType(directedness=<Directedness.UNDIRECTED: 'undirected'>, hyper=False, "
	    "multi=False, loops=False, vertex_labeling=<Labeling.NONE: 0>, "
	    "undirected_labeling=<Labeling.NONE: 0>, directed_labeling=<Labeling.NONE: "
	    "0>)");
}

TEST_CASE("the general type is above every type") {
	GraphType g = GraphType::general();
	CHECK(g.directedness == Directedness::mixed);
	CHECK(g.hyper);
	CHECK(g.multi);
	CHECK(g.loops);
	for (Part p : {Part::vertex, Part::undirected, Part::directed}) {
		CHECK(g.labeling(p) == Labeling::multi);
	}
	GraphType t;
	t.directedness = Directedness::directed;
	t.multi = true;
	CHECK(t <= g);
	CHECK(t < g);
	CHECK_FALSE(GraphType() <= t); // undirected is not below directed
	CHECK(GraphType() <= GraphType::general());
	CHECK_FALSE(g <= t);
}

TEST_CASE("directedness and labeling orders") {
	CHECK(directedness_le(Directedness::undirected, Directedness::mixed));
	CHECK(directedness_le(Directedness::directed, Directedness::mixed));
	CHECK_FALSE(directedness_le(Directedness::undirected, Directedness::directed));
	CHECK(directedness_or(Directedness::undirected, Directedness::directed) ==
	      Directedness::mixed);
	CHECK(directedness_or(Directedness::directed, Directedness::directed) ==
	      Directedness::directed);
	CHECK(labeling_fits(Labeling::none, 0));
	CHECK_FALSE(labeling_fits(Labeling::none, 1));
	CHECK(labeling_fits(Labeling::single, 1));
	CHECK_FALSE(labeling_fits(Labeling::single, 2));
	CHECK_FALSE(labeling_fits(Labeling::multi, 0));
	CHECK(labeling_fits(Labeling::multi, 5));
	CHECK(labeling_of_sizes({}) == Labeling::none);
	CHECK(labeling_of_sizes({0, 0}) == Labeling::none);
	CHECK(labeling_of_sizes({1, 1}) == Labeling::single);
	CHECK(labeling_of_sizes({1, 2}) == Labeling::multi);
	CHECK_THROWS_AS(labeling_of_sizes({1, 0}), GraphError);
	CHECK_THROWS_AS(labeling_of_sizes({2, 0}), GraphError);
	CHECK(labeling_of_sizes({2}) == Labeling::multi);
}

TEST_CASE("the join of two types") {
	GraphType a;
	a.directedness = Directedness::directed;
	a.vertex_labeling = Labeling::single;
	GraphType b;
	b.loops = true;
	b.vertex_labeling = Labeling::multi;
	GraphType j = a | b;
	CHECK(j.directedness == Directedness::mixed);
	CHECK(j.loops);
	CHECK_FALSE(j.multi);
	CHECK(j.vertex_labeling == Labeling::multi);
	CHECK(a <= j);
	CHECK(b <= j);
	GraphType s;
	s.set_labeling(Part::undirected, Labeling::single);
	CHECK(s.undirected_labeling == Labeling::single);
}

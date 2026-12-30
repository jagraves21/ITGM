// Tests for cpp/src/itgm/compression/ports.cpp
#include <doctest/doctest.h>

#include "itgm/compression/decompress.hpp"
#include "itgm/compression/ports.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::undirected;

namespace {

CompressOptions with_ports() {
	CompressOptions options;
	options.mode = Mode::lossless_ports;
	return options;
}

const Graph edge = undirected(2, {{0, 1}});

} // namespace

TEST_CASE("the thesis's labels") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const Scheme s(h, d.minimal_type(), d.alphabets(), Mode::lossless_ports);
	// Vertices: alpha, beta, gamma, Lambda, bridge. Undirected: omega, then 4 ports.
	// Directed: sigma, tau, omega, 4 tail ports, then 4 head ports.
	REQUIRE(s.ports);
	CHECK(s.lam == 3);
	CHECK(s.ports->bridge == 4);
	CHECK(s.compressed_alphabets == Alphabets(5, 5, 11));
	CHECK(s.ports->port(Part::undirected, 2) == 3);
	CHECK(s.ports->port(Part::directed, 2, true) == 9);
}

TEST_CASE("an edge between different ports uses a bridge") {
	const std::vector<Instance> instances = {Instance({0, 1}, {0}),
	                                         Instance({2, 3}, {1})};
	const Graph d = undirected(4, {{0, 1}, {2, 3}, {0, 3}});
	const Compressed c = compress(d, edge, instances, with_ports());
	CHECK(c.graph.num_vertices() == 3);
	CHECK(c.graph.vertex_labels()[2] == IntSet{2});
	CHECK(c.graph.num_edges() == 3);
	CHECK(c.decompress() == itgm_test::reordered(d, c.original_order));

	const Graph same = undirected(4, {{0, 1}, {2, 3}, {0, 2}});
	const Compressed direct = compress(same, edge, instances, with_ports());
	CHECK(direct.graph.num_vertices() == 2);
	CHECK(direct.graph.edges()[0].labels() == IntSet{0, 1});
	CHECK(direct.decompress() == itgm_test::reordered(same, direct.original_order));
}

TEST_CASE("compressed graphs that no data gives") {
	const auto example = itgm_test::thesis_case();
	const auto& d = example.data;
	const auto& h = example.pattern;
	const auto& instances = example.instances;
	const Compressed c = compress(d, h, instances, with_ports());
	const auto fails = [&](std::vector<Edge> edges, std::vector<IntSet> labels) {
		const Graph g(c.graph.num_vertices(), std::move(edges), std::move(labels),
		              c.graph.alphabets());
		return itgm_test::compression_error(
		    [&] { decompress(g, std::nullopt, h, d.minimal_type(), d.alphabets()); });
	};
	std::vector<IntSet> mixed = c.graph.vertex_labels();
	mixed[3] = {0, 3};
	CHECK(itgm_test::contains_text(fails(c.graph.edges(), mixed), "mixes"));
	const auto& labels = c.graph.vertex_labels();
	CHECK(itgm_test::contains_text(fails({Edge::undirected({3}, {0})}, labels),
	                               "no port"));
	CHECK(itgm_test::contains_text(fails({Edge::undirected({0}, {0, 1})}, labels),
	                               "no \xCE\x9B vertex"));
}

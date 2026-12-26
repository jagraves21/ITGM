// Tests for cpp/src/itgm/mining/places.cpp
#include "itgm/codes/canonical.hpp"
#include "itgm/mining/places.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::group;
using itgm_test::undirected;

namespace {

bool is_automorphism(const Graph& g, const Permutation& a) {
	std::vector<int> edges(g.num_edges());
	std::iota(edges.begin(), edges.end(), 0);
	return codes::relabel(g, inverse(a), edges) == g;
}

std::set<Permutation> brute_force(const Graph& g) {
	Permutation a(static_cast<std::size_t>(g.num_vertices()));
	std::iota(a.begin(), a.end(), 0);
	std::set<Permutation> out;
	do {
		if (is_automorphism(g, a)) {
			out.insert(a);
		}
	} while (std::next_permutation(a.begin(), a.end()));
	return out;
}

} // namespace

TEST_CASE("generators match the shared vectors") {
	const auto file = itgm_test::load_vectors("mining/symmetries.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		CAPTURE(c.at("graph").get<std::string>());
		std::vector<Permutation> expected;
		for (const std::string text : c.at("generators")) {
			expected.push_back(itgm_test::ints_from(text));
		}
		const Graph g = itgm_test::graph_from(c.at("graph"));
		CHECK(canonical_generators(g) == expected);
	}
}

TEST_CASE("canonical generators give every automorphism") {
	std::mt19937 rng(16);
	for (int i = 0; i < 300; ++i) {
		const Graph g = itgm_test::random_graph(rng, 6, 6);
		CAPTURE(g.repr());
		CHECK(group(canonical_generators(g), g.num_vertices()) == brute_force(g));
	}
}

TEST_CASE("edge generators") {
	using List = std::vector<Permutation>;
	CHECK(edge_generators(undirected(1, {{0}})) == List{});
	CHECK(edge_generators(undirected(2, {{0, 1}})) == List{{1, 0}});
	CHECK(edge_generators(Graph(2, {Edge::undirected({0, 1})},
	                            std::vector<IntSet>{{0}, {1}})) == List{});
	CHECK(edge_generators(Graph(2, {Edge::directed({0}, {1})})) == List{});
	CHECK(edge_generators(Graph(3, {Edge::directed({0, 1}, {2})})) == List{{1, 0, 2}});
}

TEST_CASE("reduced keeps the group with few generators") {
	Permutation a{0, 1, 2, 3, 4};
	std::vector<Permutation> everything;
	do {
		everything.push_back(a);
	} while (std::next_permutation(a.begin(), a.end()));
	const auto kept = reduced(everything, 5);
	CHECK(kept.size() == 10);
	CHECK(group(kept, 5).size() == 120);
	CHECK(reduced({{0, 1, 2}}, 3).empty());
}

TEST_CASE("an orbit and the members that fix its first place") {
	const Graph g = itgm_test::star(4);
	const auto generators = canonical_generators(g);
	const Place leaf{0, {{1, member}}, {member, 0}};
	const Orbit reached(leaf, generators, 5);
	CHECK(reached.size() == 4);
	CHECK(reached.places().front() == leaf);
	for (std::size_t i = 0; i < reached.size(); ++i) {
		CHECK(move_place(leaf, reached.by(i)) == reached.places()[i]);
		CHECK(reached.find(reached.places()[i]) == &reached.by(i));
	}
	CHECK_FALSE(reached.contains(Place{0, {{0, member}}, {member, 0}}));
	CHECK(reached.find(Place{1, {{1, member}}, {member, 0}}) == nullptr);
	const auto fixing = group(stabilizer(reached, generators, 5), 5);
	CHECK(fixing.size() == 6);
	for (const Permutation& a : fixing) {
		CHECK(a[1] == 1);
	}
}

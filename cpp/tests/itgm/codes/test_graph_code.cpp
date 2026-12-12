// Tests for cpp/src/itgm/codes/graph_code.cpp
#include <doctest/doctest.h>

#include <random>
#include <string>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/errors.hpp"

#include "support.hpp"

using namespace itgm;
using namespace itgm::codes;

namespace {

// Checks one codeword from the vector files: encode, both lengths, the parts,
// and that decoding gives back an isomorphic graph with the same codeword.
void check_codeword(const GraphCode& code, const Graph& g,
                    const itgm_test::json& expected) {
	const std::string bits = expected.at("bits");
	CHECK(code.encode(g).str() == bits);
	CHECK(code.length(g) == expected.at("length").get<std::uint64_t>());
	CHECK(bits.size() == expected.at("length").get<std::size_t>());
	CHECK(itgm_test::close(code.theoretical_length(g), expected.at("theoretical")));
	CHECK(code.length_of(GraphStats::of(g)) == code.length(g));
	std::string joined;
	for (const auto& part : code.parts(g)) {
		joined += part.second.str();
	}
	CHECK(joined == bits);
	Graph d = code.decode(bits);
	CHECK(is_isomorphic(d, g));
	CHECK(code.encode(d).str() == bits);
}

} // namespace

TEST_CASE("the thesis examples match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/thesis_examples.json");
	REQUIRE_FALSE(data.at("examples").empty());
	for (const auto& ex : data.at("examples")) {
		CAPTURE(ex.at("name").get<std::string>());
		Graph g = itgm_test::graph_of(ex.at("graph"));
		GraphType t = itgm_test::type_of(ex.at("type"));
		for (const auto& item : ex.at("codewords").items()) {
			// CAPTURE cannot capture structured bindings in C++17.
			const std::string name = item.key();
			const auto& expected = item.value();
			CAPTURE(name);
			check_codeword(GraphCode(t, g.alphabets(), itgm_test::config_of(name)), g,
			               expected);
		}
	}
}

TEST_CASE("the random graphs match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/random_graphs.json");
	int index = 0;
	for (const auto& c : data.at("graphs")) {
		CAPTURE(index++);
		Graph g = itgm_test::graph_of(c.at("graph"));
		GraphType t = itgm_test::type_of(c.at("minimal_type"));
		Graph h = g.as_type(t);
		for (const auto& item : c.at("codewords").items()) {
			// CAPTURE cannot capture structured bindings in C++17.
			const std::string name = item.key();
			const auto& expected = item.value();
			CAPTURE(name);
			GraphCode code(t, itgm_test::code_alphabets(g, t),
			               itgm_test::config_of(name));
			check_codeword(code, h, expected);
		}
		GraphType general = GraphType::general();
		Graph v = g.as_type(general);
		const auto& expected = c.at("general").at("delta k-n+1 refined");
		check_codeword(GraphCode(general, itgm_test::code_alphabets(g, general)), v,
		               expected);
	}
}

TEST_CASE("lengths from counts alone match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/random_graphs.json");
	for (const auto& c : data.at("stats")) {
		GraphStats s;
		const auto& j = c.at("stats");
		s.num_vertices = j.at("num_vertices");
		s.num_undirected = j.at("num_undirected");
		s.num_directed = j.at("num_directed");
		s.ones_plus = j.at("ones_plus");
		s.ones_minus = j.at("ones_minus");
		const Part parts[] = {Part::vertex, Part::undirected, Part::directed};
		for (Part p : parts) {
			for (const auto& pair : j.at("label_sizes").at(part_name(p))) {
				s.label_sizes[static_cast<int>(p)].emplace_back(pair.at(0), pair.at(1));
			}
		}
		GraphCode code(itgm_test::type_of(c.at("type")),
		               itgm_test::alphabets_of(c.at("alphabets")),
		               itgm_test::config_of(c.at("config")));
		CHECK(code.length_of(s) == c.at("length").get<std::uint64_t>());
		CAPTURE(c.at("config").get<std::string>());
		CAPTURE(c.at("stats").dump());
		CHECK(itgm_test::close(code.theoretical_length_of(s), c.at("theoretical")));
	}
}

TEST_CASE("view offsets match the shared vectors") {
	const auto data = itgm_test::load_vectors("codes/random_graphs.json");
	for (const auto& c : data.at("view_offsets")) {
		CHECK(view_offset(itgm_test::type_of(c.at("from")),
		                  itgm_test::type_of(c.at("to"))) == c.at("offset").get<int>());
	}
}

TEST_CASE("seeded random graphs round-trip under every setting") {
	std::mt19937 rng(2022);
	for (int i = 0; i < 300; ++i) {
		Graph g = itgm_test::random_graph(rng, 8, 10);
		GraphType t = g.minimal_type();
		CAPTURE(g.repr());
		for (IntegerCode ic :
		     {IntegerCode::delta, IntegerCode::gamma, IntegerCode::omega}) {
			for (CountCode cc : {CountCode::k_minus_n_plus_1, CountCode::k_plus_1}) {
				for (CanonicalForm cf : canonical_forms) {
					if (cf == CanonicalForm::lexmin && g.num_vertices() > 6) {
						continue;
					}
					CodeConfig config{cc, cf, ic};
					GraphCode code(t, g.alphabets(), config);
					Bits bits = code.encode(g);
					CHECK(bits.size() == code.length(g));
					CHECK(code.theoretical_length(g) <=
					      static_cast<double>(bits.size()) + 1e-9);
					Graph d = code.decode(bits);
					CHECK(is_isomorphic(d, g));
					// The decoder reads either form.
					CodeConfig other{cc, canonical_forms[0], ic};
					CHECK(GraphCode(t, g.alphabets(), other).decode(bits) == d);
				}
			}
		}
		// The free functions use the minimal type and the default settings.
		CHECK(encode(g) == GraphCode(t, g.alphabets()).encode(g));
		CHECK(length(g) == encode(g).size());
		CHECK(is_isomorphic(decode(encode(g), t, g.alphabets()), g));
	}
}

TEST_CASE("bad codewords and graphs raise errors") {
	GraphCode code{GraphType(), Alphabets()};
	CHECK_THROWS_AS(code.decode(std::string("")), DecodeError);
	CHECK_THROWS_AS(code.decode(std::string("1")), DecodeError);
	Bits ok = code.encode(Graph(2, {Edge::undirected({0, 1})}));
	CHECK_THROWS_AS(code.decode(ok + Bits::from_str("0")), DecodeError);
	CHECK_THROWS_AS(code.encode(Graph(2, {Edge::directed({0}, {1})})), GraphTypeError);
	CHECK(code.components().size() > 0);
	CHECK(code.components().front().name() == "vertex count");
}

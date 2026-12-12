// Helpers shared by the C++ tests: reading the JSON test vectors in
// tests/vectors/ (written by Python) into library objects.
#pragma once

#include <doctest/doctest.h>

#include <cmath>
#include <fstream>
#include <nlohmann/json.hpp>
#include <optional>
#include <sstream>
#include <string>
#include <vector>

#include "itgm/codes/config.hpp"
#include "itgm/graphs/dataset.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm_test {

using json = nlohmann::json;

// Reads tests/vectors/<name>.
inline json load_vectors(const std::string& name) {
	std::ifstream in(std::string(ITGM_TEST_VECTORS_DIR) + "/" + name);
	REQUIRE_MESSAGE(in.good(), "cannot open test vectors ", name);
	return json::parse(in);
}

// The text of a file under the repository root.
inline std::string read_repo_file(const std::string& path) {
	std::ifstream in(std::string(ITGM_REPO_ROOT) + "/" + path, std::ios::binary);
	REQUIRE_MESSAGE(in.good(), "cannot open ", path);
	std::ostringstream buf;
	buf << in.rdbuf();
	return buf.str();
}

inline std::string repo_path(const std::string& path) {
	return std::string(ITGM_REPO_ROOT) + "/" + path;
}

inline itgm::Directedness directedness_of(const std::string& name) {
	if (name == "UNDIRECTED") {
		return itgm::Directedness::undirected;
	}
	if (name == "DIRECTED") {
		return itgm::Directedness::directed;
	}
	REQUIRE(name == "MIXED");
	return itgm::Directedness::mixed;
}

inline itgm::Labeling labeling_of(const std::string& name) {
	if (name == "NONE") {
		return itgm::Labeling::none;
	}
	if (name == "SINGLE") {
		return itgm::Labeling::single;
	}
	REQUIRE(name == "MULTI");
	return itgm::Labeling::multi;
}

inline itgm::GraphType type_of(const json& j) {
	itgm::GraphType t;
	t.directedness = directedness_of(j.at("directedness"));
	t.hyper = j.at("hyper");
	t.multi = j.at("multi");
	t.loops = j.at("loops");
	t.vertex_labeling = labeling_of(j.at("vertex_labeling"));
	t.undirected_labeling = labeling_of(j.at("undirected_labeling"));
	t.directed_labeling = labeling_of(j.at("directed_labeling"));
	return t;
}

inline itgm::Alphabets alphabets_of(const json& j) {
	return itgm::Alphabets(j.at(0), j.at(1), j.at(2));
}

inline itgm::Graph graph_of(const json& j) {
	std::vector<itgm::Edge> edges;
	for (const json& e : j.at("edges")) {
		std::vector<int> labels = e.at("labels");
		if (e.contains("vertices")) {
			edges.push_back(itgm::Edge::undirected(e.at("vertices"), labels));
		} else {
			edges.push_back(itgm::Edge::directed(e.at("tail"), e.at("head"), labels));
		}
	}
	std::vector<itgm::IntSet> vertex_labels = j.at("vertex_labels");
	return itgm::Graph(j.at("num_vertices"), edges, vertex_labels,
	                   alphabets_of(j.at("alphabets")));
}

inline itgm::Dataset dataset_of(const json& j) {
	std::vector<itgm::Graph> graphs;
	for (const json& g : j.at("graphs")) {
		graphs.push_back(graph_of(g));
	}
	itgm::LabelMaps maps;
	const itgm::Part parts[] = {itgm::Part::vertex, itgm::Part::undirected,
	                            itgm::Part::directed};
	for (itgm::Part part : parts) {
		const json& m = j.at("label_maps").at(itgm::part_name(part));
		if (!m.is_null()) {
			maps.set(part, itgm::LabelMap(m.get<std::vector<std::string>>()));
		}
	}
	if (j.at("single")) {
		REQUIRE(graphs.size() == 1);
		return itgm::Dataset(graphs.front(), maps);
	}
	return itgm::Dataset(graphs, maps);
}

// A config named like "delta k-n+1 refined".
inline itgm::codes::CodeConfig config_of(const std::string& name) {
	std::istringstream in(name);
	std::string integer, count, canonical;
	in >> integer >> count >> canonical;
	itgm::codes::CodeConfig c;
	c.integer_code = itgm::codes::integer_code_from_name(integer);
	c.count_code = itgm::codes::count_code_from_name(count);
	c.canonical_form = itgm::codes::canonical_form_from_name(canonical);
	return c;
}

// Theoretical lengths in the vectors are rounded to 9 decimal places. Above
// n = 1024 they come from lgamma, and Python's lgamma and the C library's differ
// in the last bits, so large lengths are compared to 11 significant digits.
inline bool close(double actual, double expected) {
	const bool ok = std::fabs(actual - expected) <= 1e-8 + 1e-11 * std::fabs(expected);
	if (!ok) {
		MESSAGE("actual ", std::to_string(actual), ", expected ",
		        std::to_string(expected));
	}
	return ok;
}

} // namespace itgm_test

#include <algorithm>
#include <numeric>
#include <random>

namespace itgm_test {

// Seeded random graphs for property tests: any type, at most max_n vertices and
// max_e edges, labels from alphabets of size 3.
inline itgm::Graph random_graph(std::mt19937& rng, int max_n, int max_e) {
	auto below = [&](int n) {
		return std::uniform_int_distribution<int>(0, n - 1)(rng);
	};
	auto coin = [&] { return below(2) == 1; };
	const int n = 1 + below(max_n);
	const bool hyper = coin();
	const int directedness = below(3); // 0 undirected, 1 directed, 2 mixed
	itgm::Labeling labelings[3];
	for (auto& l : labelings) {
		l = static_cast<itgm::Labeling>(below(3));
	}
	auto labels = [&](itgm::Part part) {
		std::vector<int> out;
		switch (labelings[static_cast<int>(part)]) {
		case itgm::Labeling::none:
			break;
		case itgm::Labeling::single:
			out.push_back(below(3));
			break;
		case itgm::Labeling::multi:
			for (int i = 0; i < 3; ++i) {
				if (coin()) {
					out.push_back(i);
				}
			}
			if (out.empty()) {
				out.push_back(below(3));
			}
		}
		return out;
	};
	auto vertices = [&] {
		std::vector<int> out{below(n)};
		const int extra = hyper ? below(3) : (n > 1 ? 1 : 0);
		for (int i = 0; i < extra; ++i) {
			out.push_back(below(n));
		}
		return out;
	};
	std::vector<itgm::IntSet> vertex_labels;
	for (int v = 0; v < n; ++v) {
		vertex_labels.push_back(labels(itgm::Part::vertex));
	}
	std::vector<itgm::Edge> edges;
	const int e = below(max_e + 1);
	for (int i = 0; i < e; ++i) {
		const bool directed = directedness == 1 || (directedness == 2 && coin());
		if (directed) {
			edges.push_back(itgm::Edge::directed(vertices(), vertices(),
			                                     labels(itgm::Part::directed)));
		} else {
			edges.push_back(
			    itgm::Edge::undirected(vertices(), labels(itgm::Part::undirected)));
		}
	}
	return itgm::Graph(n, edges, vertex_labels, itgm::Alphabets(3, 3, 3));
}

// g with its vertices and edges shuffled.
inline itgm::Graph shuffled(std::mt19937& rng, const itgm::Graph& g) {
	std::vector<int> perm(static_cast<std::size_t>(g.num_vertices()));
	std::iota(perm.begin(), perm.end(), 0);
	std::shuffle(perm.begin(), perm.end(), rng);
	auto map = [&](const itgm::IntSet& s) {
		std::vector<int> out;
		for (int v : s) {
			out.push_back(perm[static_cast<std::size_t>(v)]);
		}
		return out;
	};
	std::vector<itgm::Edge> edges;
	for (const itgm::Edge& e : g.edges()) {
		edges.push_back(
		    e.is_directed()
		        ? itgm::Edge::directed(map(e.tail()), map(e.head()), e.labels())
				: itgm::Edge::undirected(map(e.vertices()), e.labels()));
	}
	std::shuffle(edges.begin(), edges.end(), rng);
	std::vector<itgm::IntSet> labels(g.vertex_labels().size());
	for (std::size_t v = 0; v < labels.size(); ++v) {
		labels[static_cast<std::size_t>(perm[v])] = g.vertex_labels()[v];
	}
	return itgm::Graph(g.num_vertices(), edges, labels, g.alphabets());
}

// The alphabets the vector files use for a graph code of type t: the graph's,
// with at least one label in each part that t labels.
inline itgm::Alphabets code_alphabets(const itgm::Graph& g, const itgm::GraphType& t) {
	int sizes[3];
	const itgm::Part parts[] = {itgm::Part::vertex, itgm::Part::undirected,
	                            itgm::Part::directed};
	for (itgm::Part part : parts) {
		int size = g.alphabets().size(part);
		if (t.labeling(part) != itgm::Labeling::none) {
			size = std::max(size, 1);
		}
		sizes[static_cast<int>(part)] = size;
	}
	return itgm::Alphabets(sizes[0], sizes[1], sizes[2]);
}

} // namespace itgm_test

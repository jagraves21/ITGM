// Helpers for the compression tests: the cases in tests/vectors/compression/, and
// seeded random cases.
#pragma once

#include <algorithm>
#include <numeric>
#include <random>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/compress.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/native.hpp"

#include "support.hpp"

namespace itgm_test {

struct Case {
	itgm::Graph data;
	itgm::Graph pattern;
	std::vector<itgm::compression::Instance> instances;
};

// The graph of a .itgm text.
inline itgm::Graph graph_from(const std::string& text) {
	std::istringstream in(text);
	return itgm::io::read_dataset(in)[0];
}

// Every graph, without label names.
inline itgm::Dataset dataset_from(const std::string& text) {
	std::istringstream in(text);
	return itgm::Dataset(itgm::io::read_dataset(in).graphs());
}

inline std::vector<int> ints_from(const std::string& text) {
	std::istringstream in(text);
	std::vector<int> out;
	for (int x; in >> x;) {
		out.push_back(x);
	}
	return out;
}

// An instance written as "vertices : edges".
inline itgm::compression::Instance instance_from(const std::string& line) {
	const auto colon = line.find(':');
	return itgm::compression::Instance(ints_from(line.substr(0, colon)),
	                                   ints_from(line.substr(colon + 1)));
}

inline std::vector<itgm::compression::Instance> instances_from(const json& lines) {
	std::vector<itgm::compression::Instance> out;
	for (const std::string line : lines) {
		out.push_back(instance_from(line));
	}
	return out;
}

inline Case case_of(const json& c, const std::string& instances = "instances") {
	return {graph_from(c.at("data")), graph_from(c.at("pattern")),
	        instances_from(c.at(instances))};
}

// The cases of examples.json and random_graphs.json.
inline std::vector<json> compression_cases() {
	std::vector<json> out;
	for (const char* name :
	     {"compression/examples.json", "compression/random_graphs.json"}) {
		const json file = load_vectors(name);
		out.insert(out.end(), file.at("cases").begin(), file.at("cases").end());
	}
	return out;
}

// Example 7.4 of the thesis, from examples.json.
inline Case thesis_case() {
	return case_of(load_vectors("compression/examples.json").at("cases").at(0));
}

// The message of the CompressionError that call throws, or "no error".
template <typename Call>
std::string compression_error(Call call) {
	try {
		call();
	} catch (const itgm::CompressionError& e) {
		return e.what();
	}
	return "no error";
}

inline bool contains_text(const std::string& text, const std::string& part) {
	return text.find(part) != std::string::npos;
}

// An unlabeled undirected graph.
inline itgm::Graph undirected(int n, const std::vector<itgm::IntSet>& edges) {
	std::vector<itgm::Edge> list;
	for (const itgm::IntSet& e : edges) {
		list.push_back(itgm::Edge::undirected(e));
	}
	return itgm::Graph(n, list);
}

// The data graph with the vertices that order lists, in that order.
inline itgm::Graph reordered(const itgm::Graph& g, const std::vector<int>& order) {
	std::vector<int> edges(g.num_edges());
	std::iota(edges.begin(), edges.end(), 0);
	return itgm::codes::relabel(g, order, edges);
}

// A small random graph with a pattern of one or two of its edges, so there is at
// least one instance; and every disjoint instance that a greedy pass keeps.
inline Case random_compression_case(std::mt19937& rng, int max_n, int max_e) {
	while (true) {
		const itgm::Graph data = random_graph(rng, max_n, max_e);
		if (data.num_edges() == 0) {
			continue;
		}
		const std::size_t k = std::min<std::size_t>(1 + rng() % 2, data.num_edges());
		const std::size_t first = rng() % (data.num_edges() - k + 1);
		itgm::IntSet vertices;
		for (std::size_t j = first; j < first + k; ++j) {
			for (int v : data.edges()[j].all_vertices()) {
				vertices.push_back(v);
			}
		}
		vertices = itgm::make_int_set(vertices, "vertices");
		const auto image = [&](const itgm::IntSet& side) {
			itgm::IntSet out;
			for (int v : side) {
				out.push_back(static_cast<int>(
				    std::lower_bound(vertices.begin(), vertices.end(), v) -
				    vertices.begin()));
			}
			return out;
		};
		std::vector<itgm::Edge> edges;
		for (std::size_t j = first; j < first + k; ++j) {
			const itgm::Edge& e = data.edges()[j];
			edges.push_back(
			    e.is_directed()
			        ? itgm::Edge::directed(image(e.tail()), image(e.head()), e.labels())
					: itgm::Edge::undirected(image(e.vertices()), e.labels()));
		}
		std::vector<itgm::IntSet> labels;
		for (int v : vertices) {
			labels.push_back(data.vertex_labels()[static_cast<std::size_t>(v)]);
		}
		const itgm::Graph pattern(static_cast<int>(vertices.size()), edges, labels,
		                          data.alphabets());
		std::vector<itgm::compression::Instance> chosen;
		std::vector<int> used;
		for (const auto& x : itgm::compression::find_instances(data, pattern)) {
			if (std::none_of(x.vertices.begin(), x.vertices.end(), [&](int v) {
				    return std::find(used.begin(), used.end(), v) != used.end();
			    })) {
				chosen.push_back(x);
				used.insert(used.end(), x.vertices.begin(), x.vertices.end());
			}
		}
		return {data, pattern, chosen};
	}
}

} // namespace itgm_test

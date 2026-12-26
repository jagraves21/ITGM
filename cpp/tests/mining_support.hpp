// Helpers for the mining tests.
#pragma once

#include <algorithm>
#include <memory>
#include <random>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "itgm/mining/extend.hpp"
#include "itgm/mining/places.hpp"

#include "compression_support.hpp"

namespace itgm_test {

inline itgm::Graph star(int leaves) {
	std::vector<itgm::IntSet> edges;
	for (int i = 1; i <= leaves; ++i) {
		edges.push_back({0, i});
	}
	return undirected(leaves + 1, edges);
}

inline itgm::Graph cycle(int n) {
	std::vector<itgm::IntSet> edges;
	for (int i = 0; i < n; ++i) {
		edges.push_back(itgm::make_int_set({i, (i + 1) % n}, "vertices"));
	}
	return undirected(n, edges);
}

inline itgm::Graph complete(int n) {
	std::vector<itgm::IntSet> edges;
	for (int i = 0; i < n; ++i) {
		for (int j = i + 1; j < n; ++j) {
			edges.push_back({i, j});
		}
	}
	return undirected(n, edges);
}

// The message of the MiningError that call throws, or "no error".
template <typename Call>
std::string mining_error(Call call) {
	try {
		call();
	} catch (const itgm::MiningError& e) {
		return e.what();
	}
	return "no error";
}

inline std::shared_ptr<const itgm::Graph> shared(itgm::Graph g) {
	return std::make_shared<const itgm::Graph>(std::move(g));
}

// "vertices : edges", as in the shared vectors.
inline std::string line_of(const itgm::compression::Instance& x) {
	std::string out;
	for (int v : x.vertices) {
		out += std::to_string(v) + " ";
	}
	out += ": ";
	for (std::size_t i = 0; i < x.edges.size(); ++i) {
		out += (i > 0 ? " " : "") + std::to_string(x.edges[i]);
	}
	return out;
}

// Every member of the group.
inline std::set<itgm::mining::Permutation>
group(const std::vector<itgm::mining::Permutation>& generators, int n) {
	itgm::mining::Permutation identity(static_cast<std::size_t>(n));
	std::iota(identity.begin(), identity.end(), 0);
	std::set<itgm::mining::Permutation> out{identity};
	std::vector<itgm::mining::Permutation> left{identity};
	while (!left.empty()) {
		const auto x = left.back();
		left.pop_back();
		for (const auto& a : generators) {
			auto y = itgm::mining::compose(a, x);
			if (out.insert(y).second) {
				left.push_back(std::move(y));
			}
		}
	}
	return out;
}

// The one pattern with an edge of data whose edges all look the same, to be extended.
struct SingleEdge {
	itgm::mining::Extender x;
	itgm::mining::Parent parent;

	explicit SingleEdge(itgm::Graph data)
	    : x(shared(std::move(data))), parent(make(x)) {}

private:
	static itgm::mining::Parent make(const itgm::mining::Extender& x) {
		const auto found = x.single_edges();
		REQUIRE(found.size() == 1);
		return {x, found[0].graph, found[0].instances,
		        itgm::mining::edge_generators(*found[0].graph)};
	}
};

} // namespace itgm_test

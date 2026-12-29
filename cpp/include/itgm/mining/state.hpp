// itgm/mining/state.hpp -- what a search that extends one pattern at a time needs to go
// on later. itgm.mining.state in Python describes the files that hold it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

#include "itgm/graphs/graph.hpp"
#include "itgm/mining/places.hpp"
#include "itgm/mining/result.hpp"

namespace itgm::mining {

// A pattern to be extended.
struct Known {
	int id = 0;
	std::shared_ptr<const Graph> graph;
	// Empty until they are needed, if they come from the canonical search.
	std::optional<std::vector<Permutation>> generators;
};

// A pattern that was found, by its first score.
struct FoundPattern {
	int size = 0;
	std::size_t num_instances = 0;
	double mdl = 0;
	std::optional<double> importance;
	std::vector<int> smallest; // the key of its smallest instance
	std::size_t num_graphs = 1;
};

// Where a random search is.
struct Walks {
	std::uint64_t random = 0; // the state of its number generator
	std::optional<int> at;
	std::optional<int> next;
	std::vector<int> start;
	std::map<int, std::vector<int>> children;
};

struct SearchState {
	// A pattern that can be among the best, with its first and, if it has one, second
	// score.
	struct Scored {
		MinedPattern first;
		std::optional<MinedPattern> second;
	};

	double uncompressed = 0;
	std::vector<SizeCount> sizes;
	std::vector<FoundPattern> found; // every pattern, by ID
	std::vector<Known> waiting;
	std::vector<std::vector<Scored>> best; // for each size
	std::size_t extended = 0;
	std::size_t skipped = 0;
	// Whether some of the patterns that the search starts from are still missing.
	bool starting = false;
	std::optional<Walks> walks;
	// Every pattern by its first score, and the steps between them, if the extension
	// graph is wanted.
	std::vector<MinedPattern> patterns;
	std::vector<Link> links;

	// The graphs of the patterns that wait or can be among the best, by ID.
	std::map<int, std::shared_ptr<const Graph>> graphs() const;
};

} // namespace itgm::mining

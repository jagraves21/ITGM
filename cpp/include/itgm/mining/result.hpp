// itgm/mining/result.hpp -- what a search returns.
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/compression/collection.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::mining {

class InstanceList;
struct Origin;

// A pattern and its score. Exact lengths are whole numbers, which a double holds
// exactly up to 2^53.
struct MinedPattern {
	// Patterns are numbered 0, 1, 2, ... in the order they are found.
	int id = 0;
	std::shared_ptr<const Graph> graph;
	// Its number of edges, plus the labels beyond the first of each vertex and edge.
	int size = 0;
	double pattern_length = 0; // L(H), in bits
	double data_length = 0;    // L(D | H), in bits
	double uncompressed = 0;   // L(D), in bits
	// How many instances it has in the data, overlapping ones included. In
	// multi-labeled data, two that use different labels of the same vertices and edges
	// count as two.
	std::size_t num_instances = 0;
	// Whether the disjoint instances behind the score are proven to be a best choice.
	bool optimal = false;
	// The disjoint instances that the score compresses the data by. In a collection,
	// the vertices of all graphs are numbered in one sequence, and so are the edges;
	// MiningResult::by_graph gives the numbers of each graph.
	std::vector<compression::Instance> instances;
	// What the search's importance function returned, if it had one.
	std::optional<double> importance;
	// Whether the search's filter hid the pattern from the best ones.
	bool hidden = false;
	// How many graphs of a collection have an instance: the pattern's graph support.
	std::size_t num_graphs = 1;

	// L(H) + L(D | H), in bits.
	double mdl() const {
		return pattern_length + data_length;
	}
	// L(D) minus mdl().
	double bits_saved() const {
		return uncompressed - mdl();
	}
};

// How many patterns of one size were searched, and their instances.
struct SizeCount {
	std::size_t patterns = 0;
	std::uint64_t instances = 0;

	friend bool operator==(const SizeCount& a, const SizeCount& b) {
		return a.patterns == b.patterns && a.instances == b.instances;
	}
};

// (parent, child) IDs: the child is the parent with one more edge or label.
using Link = std::pair<int, int>;

// Every pattern searched, and which ones grow into which. A single edge has no
// parent, unless the search started from a single vertex that it was given.
struct ExtensionGraph {
	std::vector<MinedPattern> patterns; // by ID
	std::vector<Link> links;            // sorted

	// The IDs of the patterns one step larger, and one step smaller.
	std::vector<int> children(int id) const;
	std::vector<int> parents(int id) const;
};

// The result of mine().
struct MiningResult {
	// The best patterns, best first. Only patterns that save bits are listed, unless
	// the search had an importance function.
	std::vector<MinedPattern> patterns;
	double uncompressed = 0; // L(D), in bits
	// The largest pattern size that was searched.
	int largest_size = -1;
	// Whether the search did all that it was asked for. False when it stopped because
	// the next size could have had too many instances or did not fit on the disk, at
	// max_patterns, or when a watch function stopped it. See also exhaustive.
	bool complete = false;
	// Why the search ended.
	std::string stopped;
	// How many patterns and instances of size 0, 1, 2, ... were searched.
	std::vector<SizeCount> sizes;
	// Every pattern searched and the steps between them, if asked for.
	std::optional<ExtensionGraph> extension_graph;
	// Every instance of the patterns above, by ID, if a search in memory kept them.
	// Run::instances reads them from a results folder.
	std::map<int, std::shared_ptr<const InstanceList>> instances;
	// What went wrong without changing the result.
	std::vector<std::string> warnings;
	// What the search was given, for save_result.
	std::shared_ptr<const Origin> origin;

	// Whether every pattern that max_size, min_instances, min_graphs, the filter and
	// the initial patterns allow was searched. A beam search is exhaustive only if it
	// is complete and no size that it extended had more patterns than its beam_width.
	// A complete branch and bound search counts as exhaustive: what it left out cannot
	// be among the best patterns.
	bool exhaustive() const;
	// The instances of one of its patterns in each graph of a collection, with that
	// graph's own numbers.
	compression::InstanceLists
	by_graph(const std::vector<compression::Instance>& instances) const;
};

} // namespace itgm::mining

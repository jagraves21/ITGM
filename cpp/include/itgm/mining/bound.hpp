// itgm/mining/bound.hpp -- branch and bound: leaving out patterns that cannot lead to
// one of the best.
//
// Bound works out a number that L(Q) + L(D | Q) cannot go below for any pattern Q that
// contains a given one and is not larger than max_size; docs/theory/mining.md says why.
// A Miner with SearchBy::branch_and_bound is a breadth-first search that leaves out the
// patterns for which this number is worse than the scores of top_k patterns that it
// knows already. A beam search finds the first of those.
//
// The bound is for the lossless mode and for a single undirected graph without
// hyperedges, loops or parallel edges, whose vertices and edges have at most one label
// each.
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <optional>
#include <utility>
#include <vector>

#include "itgm/codes/config.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/graphs/dataset.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm::mining {

// Throws MiningError if the bound does not hold for the data.
void check_bounded(const Dataset& data);

// The neighbors of each vertex, sorted.
using Neighbors = std::vector<std::vector<int>>;

// out[p][v]: no connected set of p vertices that contains v has more edges inside, for
// p from 2 to largest.
//
// The sets are listed as long as that takes few steps, which gives the exact numbers.
// For larger sets, an edge inside a set of p vertices is also inside p - 2 of the p
// sets that lack one of them. So the edges of those sets add up to p - 2 times those of
// the whole set.
std::vector<std::vector<int>> inner_edges(const Neighbors& near, int largest);

// One vertex of each instance, so that many instances have the same one. rows has the p
// vertices of each instance, one after another, which are less than n.
std::vector<int> hubs(const std::vector<int>& rows, std::size_t p, int n);

// Says which patterns can lead to one whose score is at most the threshold.
class Bound {
public:
	// The data must pass check_bounded. graph_type defaults to its minimal type; the
	// data must be viewed as a graph of that type already, as a Miner does.
	Bound(const Graph& data, int max_size,
	      const std::optional<GraphType>& graph_type = std::nullopt,
	      const codes::CodeConfig& config = {}, bool theoretical = false);

	// Infinite at first.
	double threshold() const {
		return threshold_;
	}
	void set_threshold(double score) {
		threshold_ = score;
	}
	// Whether a pattern with p vertices and q edges, or a larger one that contains it,
	// may have a score of at most the threshold. With larger, only the larger ones
	// count. rows has the p data vertices of all its instances, one instance after
	// another; an instance may be there more than once.
	bool allows(int p, int q, const std::vector<int>& rows, bool larger = false);

private:
	// What a pattern with p vertices and q edges costs, whatever it looks like: base[k]
	// is the least that L(Q) + L(D | Q) can be with k instances, without what the edges
	// at their vertices add: end for each end of an edge that leaves an instance, and
	// at least loop, which can be negative, for each other edge between two vertices of
	// an instance.
	struct Costs {
		std::vector<double> base;
		double end = 0;
		double loop = 0;
	};
	struct Instances;

	codes::GraphStats stats(std::uint64_t n, std::uint64_t m, bool labeled) const;
	const Costs& costs_of(int p, int q);
	Costs work_out(int p, int q) const;
	bool may_reach(int p, int q, int added, Instances& instances);

	double threshold_;
	std::uint64_t num_vertices_;
	std::uint64_t num_edges_;
	int max_size_;
	GraphType type_;
	codes::CodeConfig config_;
	bool theoretical_;
	codes::GraphCode plain_;
	codes::GraphCode code_; // of the compressed graph
	double header_;
	Neighbors near_;
	std::vector<std::vector<int>> inner_;
	std::vector<double> lowest_; // the sums of the smallest degrees that are not 0
	std::map<std::pair<int, int>, Costs> costs_;
};

} // namespace itgm::mining

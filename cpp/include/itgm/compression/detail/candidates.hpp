// itgm/compression/detail/candidates.hpp -- the candidate instances of one
// selection, and fast lengths for sets of them (not public API).
//
// In the lossless and non-collapsing modes, each instance changes the compressed
// graph's counts and the attachments' length by amounts that do not depend on the
// other instances chosen, even when an edge joins two of them. So L(D | H) of a set
// follows from sums over its instances:
//
//     length = graph code length(sum of the count changes) + sum of the costs
//
// The counts of vertices and edges change by the same amount for every instance, so
// they follow from how many are chosen; only the counts that differ between
// instances (the ones of the incidence matrices and, in multi-labeled parts, the
// label-set sizes) are summed, as the instance's change vector.
#pragma once

#include <cstdint>
#include <map>
#include <memory>
#include <unordered_map>
#include <utility>
#include <vector>

#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/compression/scheme.hpp"

namespace itgm::compression::detail {

using Change = std::vector<std::int64_t>;

// How many instances, and the sum of their change vectors.
struct Key {
	std::int64_t k = 0;
	Change change;

	friend bool operator==(const Key& a, const Key& b) {
		return a.k == b.k && a.change == b.change;
	}
};

struct KeyHash {
	std::size_t operator()(const Key& key) const;
};

// A key with the summed cost.
struct Total {
	Key key;
	double cost = 0;
};

// A count that can differ between instances: (plus_ones, 0), (minus_ones, 0), or
// (part, set size) for the number of label sets of that size.
using CountName = std::pair<int, std::uint64_t>;
inline constexpr int plus_ones = -2;
inline constexpr int minus_ones = -1;

class Bounds;

// Instances to choose from, in an additive mode, with their parts of the length.
// Instances are referred to by their index. Lengths are whole numbers unless
// theoretical. The data, the instances and the scheme must outlive it.
class Candidates {
public:
	Candidates(const Graph& data, const std::vector<Instance>& instances,
	           const Scheme& scheme, const codes::CodeConfig& config, bool theoretical);
	~Candidates();

	const std::vector<Instance>& instances() const {
		return instances_;
	}
	std::size_t size() const {
		return instances_.size();
	}
	const std::vector<int>& vertices(int i) const {
		return instances_[static_cast<std::size_t>(i)].vertices;
	}
	int pattern_vertices() const {
		return scheme_.pattern.num_vertices();
	}
	// The bits of instance i's attachments (0 in the non-collapsing mode).
	double cost(int i) const {
		return costs_[static_cast<std::size_t>(i)];
	}
	const Change& change(int i) const {
		return changes_[static_cast<std::size_t>(i)];
	}
	// The instances at a data vertex, in order.
	const std::vector<int>& at(int v) const {
		return at_[static_cast<std::size_t>(v)];
	}
	int num_data_vertices() const {
		return static_cast<int>(at_.size());
	}
	// How many instances are at instance i's vertices, summed over them.
	std::size_t overlaps(int i) const;

	// No instances.
	Total zero() const;
	void add(Total& total, int i) const;
	void remove(Total& total, int i) const;
	// The total of disjoint instances.
	Total total(const std::vector<int>& chosen) const;

	// The header and the compressed graph's codeword, in bits.
	double graph_length(const Key& key);
	double length(const Total& total) {
		return graph_length(total.key) + total.cost;
	}
	// No more than graph_length after adding any `more` instances to these (infinite
	// if there is no room).
	double least_graph_length(const Key& key, std::int64_t more);

private:
	friend class Bounds;

	codes::GraphStats stats(const Key& key) const;

	const std::vector<Instance>& instances_;
	const Scheme& scheme_;
	bool theoretical_;
	codes::GraphCode code_;
	double header_ = 0;
	codes::GraphStats base_;
	std::map<CountName, std::int64_t> base_counts_;
	// The counts that every instance changes by the same amount, and the others, whose
	// changes are the entries of the change vectors.
	std::map<CountName, std::int64_t> same_;
	std::vector<CountName> names_;
	std::vector<Change> changes_;
	std::vector<double> costs_;
	std::vector<std::vector<int>> at_;
	std::int64_t per_instance_[3]; // vertices, undirected and directed edges
	std::unordered_map<Key, double, KeyHash> lengths_;
	std::unique_ptr<Bounds> bounds_;
};

} // namespace itgm::compression::detail

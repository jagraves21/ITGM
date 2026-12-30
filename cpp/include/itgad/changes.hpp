// itgad/changes.hpp -- the changes that turn the norm into what is in the data, and
// what they cost.
//
// A near match lays a part of the norm over the data (see near.hpp). Its changes are
// what it takes to get from the norm to that part of the data. An extra part is an edge
// that is attached to an instance (see extra.hpp). GBAD counts each change as 1; Costs
// can weigh the kinds differently.
#pragma once

#include <optional>
#include <tuple>
#include <vector>

#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgad {

// What is different.
enum class ChangeKind {
	vertex_label,
	edge_label,
	missing_vertex,
	missing_edge,
	extra_vertex,
	extra_edge
};

// "vertex-label", "edge-label", "missing-vertex", "missing-edge", "extra-vertex" or
// "extra-edge".
const char* change_kind_name(ChangeKind kind);

// One difference from the norm.
struct Change {
	ChangeKind kind;
	// The norm's vertex or edge, or the data's if it is extra.
	int where;
	// The label of the norm that is not there, if a label changed.
	std::optional<int> label = std::nullopt;
	// The label that is there instead. Empty in a multi-labeled part, where a label can
	// only be missing: labels beyond the norm's are not a difference.
	std::optional<int> found = std::nullopt;

	friend bool operator==(const Change& a, const Change& b) {
		return a.tie() == b.tie();
	}
	friend bool operator!=(const Change& a, const Change& b) {
		return !(a == b);
	}
	friend bool operator<(const Change& a, const Change& b) {
		return a.tie() < b.tie();
	}

private:
	std::tuple<const ChangeKind&, const int&, const std::optional<int>&,
	           const std::optional<int>&>
	tie() const {
		return {kind, where, label, found};
	}
};

// The cost of each kind of change, a number above 0.
//
// GBAD's costs are all 1, the default. The score is the cost times the frequency (for
// an extra part, the average cost times its share of the extra parts), and the lowest
// is the most anomalous, so a lower cost makes a kind of change count as more
// anomalous.
struct Costs {
	double vertex_label = 1;
	double edge_label = 1;
	double missing_vertex = 1;
	double missing_edge = 1;
	double extra_vertex = 1;
	double extra_edge = 1;

	// Throws AnomalyError unless every cost is a number above 0.
	void check() const;
	// The cost of all the changes together.
	double of(const std::vector<Change>& changes) const;
};

// The changes of the near match that lays norm over these data vertices and edges, in
// which -1 stands for a missing one: vertices first, each part in order.
std::vector<Change> changes_of(const itgm::Graph& data, const itgm::Graph& norm,
                               const itgm::GraphType& data_type,
                               const std::vector<int>& vertices,
                               const std::vector<int>& edges);

} // namespace itgad

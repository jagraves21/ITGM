// itgad/extra.hpp -- finding the extra parts at the instances of a pattern.
//
// An extra edge is a data edge that touches an instance of the norm and is not in any
// instance. It may bring new vertices. The instance with the edge is an extension of
// the norm, as in GBAD-P.
//
// An edge can touch several instances, and so extend the norm in several ways. It is
// reported once, in the way that most extra edges have: the most normal explanation.
#pragma once

#include <cstddef>
#include <tuple>
#include <utility>
#include <vector>

#include "itgm/compression/instances.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgad {

// How an extra edge is attached to the norm.
struct Attachment {
	bool directed = false;
	// (vertex of the norm, role) for each of its vertices that is in the instance,
	// sorted. The roles are those of itgm::edge_ends.
	std::vector<std::pair<int, int>> inside;
	// (role, labels) for each new vertex, sorted.
	std::vector<std::pair<int, itgm::IntSet>> outside;
	itgm::IntSet labels;

	friend bool operator==(const Attachment& a, const Attachment& b) {
		return a.tie() == b.tie();
	}
	friend bool operator<(const Attachment& a, const Attachment& b) {
		return a.tie() < b.tie();
	}

private:
	std::tuple<const bool&, const std::vector<std::pair<int, int>>&,
	           const std::vector<std::pair<int, itgm::IntSet>>&, const itgm::IntSet&>
	tie() const {
		return {directed, inside, outside, labels};
	}
};

// An extra edge and the instance that it is attached to.
struct ExtraEdge {
	// The data vertex and edge for each of the norm's.
	std::vector<int> vertices;
	std::vector<int> edges;
	// The extra data edge.
	int extra = 0;
	// How many extra edges can be attached in a way that looks the same, itself
	// included: the norm with the edge is isomorphic.
	std::size_t frequency = 0;
};

// How the data edge extra is attached to the instance on these vertices.
Attachment attachment_of(const itgm::Graph& data, const std::vector<int>& vertices,
                         int extra);

// The extra edges at the instances of norm (every one in the data), each once, sorted
// by instance and edge. With overlap, an edge that is in an instance is still extra to
// the others.
std::vector<ExtraEdge>
extra_edges(const itgm::Graph& data, const itgm::Graph& norm,
            const std::vector<itgm::compression::Instance>& instances,
            bool overlap = false);

} // namespace itgad

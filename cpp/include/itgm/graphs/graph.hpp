// itgm/graphs/graph.hpp -- the general graph: a multi-labeled mixed
// multi-hypergraph.
//
// * Vertices are 0 .. n-1 with n >= 1.
// * Edges are kept in insertion order and referred to by index, which is how
//   parallel edges are told apart.
// * Every vertex and edge has a (possibly empty) set of integer labels. Within one
//   part (vertices, undirected edges, directed edges) every element is unlabeled,
//   or every element is labeled.
//
// A Graph is immutable. Use GraphBuilder to build or change one.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/graphs/edges.hpp"
#include "itgm/graphs/graph_type.hpp"
#include "itgm/graphs/labels.hpp"

namespace itgm {

class Graph {
public:
	// Throws GraphError if the graph is malformed: no vertices, an edge on a
	// missing vertex, a part with labeled and unlabeled elements, or a label
	// outside the given alphabets. Without alphabets, each is the largest label of
	// its part plus one.
	explicit Graph(int num_vertices, std::vector<Edge> edges = {},
	               std::optional<std::vector<IntSet>> vertex_labels = std::nullopt,
	               std::optional<Alphabets> alphabets = std::nullopt);

	int num_vertices() const {
		return n_;
	}
	const std::vector<IntSet>& vertex_labels() const {
		return vertex_labels_;
	}
	const std::vector<Edge>& edges() const {
		return edges_;
	}
	const Alphabets& alphabets() const {
		return alphabets_;
	}
	std::size_t num_edges() const {
		return edges_.size();
	}
	// Indices of the undirected edges, in order.
	const std::vector<int>& undirected_edges() const {
		return undirected_;
	}
	// Indices of the directed edges, in order.
	const std::vector<int>& directed_edges() const {
		return directed_;
	}
	// Indices of the edges that contain vertex v (in a tail, head or set).
	const std::vector<int>& incident_edges(int v) const;
	// The label sets of one part's elements, in order.
	std::vector<IntSet> label_sets(Part part) const;
	// (label set size, how many elements) pairs of one part, sorted. These counts and
	// the two below are found once, when the graph is built.
	const std::vector<std::pair<std::uint64_t, std::uint64_t>>&
	label_sizes(Part part) const {
		return label_sizes_[static_cast<std::size_t>(part)];
	}
	// The sizes of all heads and undirected edges, added up.
	std::uint64_t total_plus() const {
		return total_plus_;
	}
	// The sizes of all tails, added up.
	std::uint64_t total_minus() const {
		return total_minus_;
	}

	// The most restrictive GraphType this graph satisfies. A graph with no edges
	// reports undirected.
	const GraphType& minimal_type() const {
		return minimal_type_;
	}
	// Whether as_type can convert this graph to type t: minimal_type() <= t,
	// except that a graph with no edges can be viewed with any directedness.
	bool can_view_as(const GraphType& t) const;
	// Whether this graph satisfies every flag of t as it stands.
	bool is_of_type(const GraphType& t) const;
	// Throws GraphTypeError naming the first element that breaks t.
	void validate(const GraphType& t) const;
	// This graph viewed as type t: a part that is unlabeled but must be labeled
	// under t gets the label 0 on every element, in an alphabet of size at least
	// 1. Throws GraphTypeError if t is not at least the minimal type.
	Graph as_type(const GraphType& t) const;

	// Same number of vertices, vertex labels, multiset of edges and alphabets.
	friend bool operator==(const Graph& a, const Graph& b);
	friend bool operator!=(const Graph& a, const Graph& b) {
		return !(a == b);
	}
	std::size_t hash() const {
		return hash_;
	}

	// Python's repr.
	std::string repr() const;

private:
	Labeling labeling(Part part) const;

	int n_;
	std::vector<IntSet> vertex_labels_;
	std::vector<Edge> edges_;
	Alphabets alphabets_;
	std::vector<int> undirected_;
	std::vector<int> directed_;
	std::vector<std::vector<int>> incidence_;
	std::vector<Edge> edge_multiset_; // edges, sorted
	std::array<std::vector<std::pair<std::uint64_t, std::uint64_t>>, 3> label_sizes_;
	std::uint64_t total_plus_ = 0;
	std::uint64_t total_minus_ = 0;
	GraphType minimal_type_;
	std::size_t hash_ = 0;
};

} // namespace itgm

template <>
struct std::hash<itgm::Graph> {
	std::size_t operator()(const itgm::Graph& g) const {
		return g.hash();
	}
};

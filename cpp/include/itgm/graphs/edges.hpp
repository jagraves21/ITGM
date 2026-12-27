// itgm/graphs/edges.hpp -- edges of the general graph.
//
// An undirected edge joins a non-empty set of vertices. A directed edge goes from
// a non-empty tail set to a non-empty head set; the two sets may overlap. Both
// carry a (possibly empty) set of integer labels. Sets are sorted vectors without
// duplicates.
#pragma once

#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "itgm/graphs/labels.hpp"

namespace itgm {

// A sorted set of non-negative ints (vertices or labels).
using IntSet = std::vector<int>;

// Sorts values and drops duplicates; throws GraphError naming what if a value is
// negative.
IntSet make_int_set(std::vector<int> values, const char* what);

class Edge {
public:
	// An undirected (hyper)edge on a non-empty set of vertices.
	static Edge undirected(std::vector<int> vertices, std::vector<int> labels = {});
	// A directed (hyper)edge from a non-empty tail set to a non-empty head set.
	static Edge directed(std::vector<int> tail, std::vector<int> head,
	                     std::vector<int> labels = {});

	bool is_directed() const {
		return directed_;
	}
	Part part() const {
		return directed_ ? Part::directed : Part::undirected;
	}
	// The vertex set of an undirected edge (empty for a directed edge).
	const IntSet& vertices() const {
		return directed_ ? empty_ : plus_;
	}
	// The tail of a directed edge (empty for an undirected edge).
	const IntSet& tail() const {
		return minus_;
	}
	// The head of a directed edge (empty for an undirected edge).
	const IntSet& head() const {
		return directed_ ? plus_ : empty_;
	}
	// The vertices with +1 in the incidence matrix I+: an undirected edge's
	// vertices, or a directed edge's head.
	const IntSet& plus() const {
		return plus_;
	}
	// The vertices in I-: a directed edge's tail.
	const IntSet& minus() const {
		return minus_;
	}
	const IntSet& labels() const {
		return labels_;
	}
	// Every vertex of the edge, sorted.
	IntSet all_vertices() const;
	// An undirected edge with one vertex, or a directed edge whose tail and head
	// intersect.
	bool is_loop() const;
	// An undirected edge with more than two vertices, or a directed edge with more
	// than one vertex in its tail or head.
	bool is_hyper() const;

	// The same edge with other labels.
	Edge with_labels(std::vector<int> labels) const;

	// Compares kind and vertex sets, ignoring labels (Python's endpoint_key).
	friend bool endpoints_less(const Edge& a, const Edge& b);
	friend bool same_endpoints(const Edge& a, const Edge& b);
	// Compares the whole edge, labels included (Python's sort_key).
	friend bool operator<(const Edge& a, const Edge& b);
	friend bool operator==(const Edge& a, const Edge& b);
	friend bool operator!=(const Edge& a, const Edge& b) {
		return !(a == b);
	}

	// Python's repr: UndirectedEdge({0, 1}, labels={2}) or DirectedEdge({0}, {1}).
	std::string repr() const;

private:
	Edge() = default;
	auto endpoint_tuple() const {
		return std::tie(directed_, minus_, plus_);
	}

	bool directed_ = false;
	IntSet plus_;
	IntSet minus_;
	IntSet labels_;
	static const IntSet empty_;
};

bool endpoints_less(const Edge& a, const Edge& b);
bool same_endpoints(const Edge& a, const Edge& b);

// What a vertex is to an edge.
enum Role : int { member = 0, tail = 1, head = 2, both = 3 };

// An edge's (vertex, role) pairs, sorted.
using Ends = std::vector<std::pair<int, int>>;

// The vertices of edge with their roles.
Ends edge_ends(const Edge& edge);

} // namespace itgm

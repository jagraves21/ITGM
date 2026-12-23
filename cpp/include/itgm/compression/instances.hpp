// itgm/compression/instances.hpp -- instances of a pattern in a graph, and the
// checks compression needs.
//
// An Instance says where one copy of the pattern H sits in the data graph D. The
// instances used for one compression must not overlap: no vertex of D (and so no
// edge) is in two of them. Edges between instances are fine.
#pragma once

#include <string>
#include <tuple>
#include <vector>

#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm::compression {

// One copy of a pattern in a graph: vertices[x] is the data vertex for pattern
// vertex x, and edges[k] is the index of the data edge for pattern edge k.
struct Instance {
	std::vector<int> vertices;
	std::vector<int> edges;

	Instance() = default;
	// Throws CompressionError for a negative number.
	explicit Instance(std::vector<int> vertices, std::vector<int> edges = {});

	// Python's repr: Instance(vertices=[0, 1], edges=[0]).
	std::string repr() const;

	friend bool operator==(const Instance& a, const Instance& b) {
		return a.vertices == b.vertices && a.edges == b.edges;
	}
	friend bool operator!=(const Instance& a, const Instance& b) {
		return !(a == b);
	}
	friend bool operator<(const Instance& a, const Instance& b) {
		return std::tie(a.vertices, a.edges) < std::tie(b.vertices, b.edges);
	}
};

// Throws CompressionError unless pattern is a graph of data_type whose labels lie
// in data's alphabets, since it is sent with the same code as the data.
void check_pattern(const Graph& pattern, const Graph& data, const GraphType& data_type);

// Throws CompressionError unless every instance is a valid copy of pattern in
// data and no two share a vertex or edge. Each pattern vertex and edge must map to
// a data vertex and edge with the same labels (a superset, for a multi-labeled
// part), and each pattern edge onto a data edge of the same kind with exactly the
// mapped vertices.
void check_instances(const Graph& data, const Graph& pattern,
                     const std::vector<Instance>& instances,
                     const GraphType& data_type);

// The part of check_instances that keeps numbers in range: throws CompressionError
// unless every instance has as many vertices and edges as the pattern, all of them
// in data. The functions with a check option do this even without it.
void check_shapes(const Graph& data, const Graph& pattern,
                  const std::vector<Instance>& instances);

namespace detail {

// Whether a data element's labels match a pattern element's: a superset if the
// part is multi-labeled, and the same labels otherwise.
bool labels_fit(const IntSet& data, const IntSet& pattern, Labeling labeling);

} // namespace detail

} // namespace itgm::compression

// itgm/graphs/graph_type.hpp -- the flags that describe a restriction of the
// general graph.
//
// ITGM's general graph is a multi-labeled mixed multi-hypergraph with loops. A
// GraphType restricts it along seven independent flags. Types are partially
// ordered: t1 <= t2 means every graph of type t1 can be viewed as type t2.
#pragma once

#include <string>
#include <vector>

#include "itgm/graphs/labels.hpp"

namespace itgm {

// Which kinds of edges a graph may have.
enum class Directedness { undirected, directed, mixed };

// "undirected", "directed" or "mixed".
const char* directedness_name(Directedness d);
// d1 <= d2: d1 is d2, or d2 is mixed.
bool directedness_le(Directedness a, Directedness b);
// The smallest directedness that both are restrictions of.
Directedness directedness_or(Directedness a, Directedness b);

// How many labels each element of one part carries: none, exactly one, or a
// non-empty set. Ordered none < single < multi.
enum class Labeling { none = 0, single = 1, multi = 2 };

// "NONE", "SINGLE" or "MULTI", as Python's Labeling.name.
const char* labeling_name(Labeling l);
// Whether an element with num_labels labels fits labeling l.
bool labeling_fits(Labeling l, std::size_t num_labels);
// The most restrictive labeling that fits every size. Throws GraphError if
// labeled and unlabeled elements are mixed. No sizes gives none.
Labeling labeling_of_sizes(const std::vector<std::size_t>& sizes);

// A restriction of the general graph, given by seven independent flags. The
// defaults describe the most restrictive type: a simple, undirected, unlabeled
// graph without loops.
struct GraphType {
	Directedness directedness = Directedness::undirected;
	bool hyper = false;
	bool multi = false;
	bool loops = false;
	Labeling vertex_labeling = Labeling::none;
	Labeling undirected_labeling = Labeling::none;
	Labeling directed_labeling = Labeling::none;

	// The multi-labeled mixed multi-hypergraph with loops.
	static GraphType general();
	// A simple undirected unlabeled graph without loops.
	static GraphType simple() {
		return GraphType{};
	}

	Labeling labeling(Part part) const;
	void set_labeling(Part part, Labeling l);

	// Python's repr of the dataclass, used in error messages.
	std::string repr() const;

	friend bool operator==(const GraphType& a, const GraphType& b);
	friend bool operator!=(const GraphType& a, const GraphType& b) {
		return !(a == b);
	}
	// The partial order: every flag of a is at most the one of b.
	friend bool operator<=(const GraphType& a, const GraphType& b);
	friend bool operator>=(const GraphType& a, const GraphType& b) {
		return b <= a;
	}
	friend bool operator<(const GraphType& a, const GraphType& b) {
		return a <= b && a != b;
	}
	friend bool operator>(const GraphType& a, const GraphType& b) {
		return b < a;
	}
	// The smallest type that both a and b are restrictions of.
	friend GraphType operator|(const GraphType& a, const GraphType& b);
};

} // namespace itgm

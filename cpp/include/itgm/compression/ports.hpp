// itgm/compression/ports.hpp -- port labels: the other way to make compression
// lossless.
//
// The lossless-ports mode puts the attachments into the compressed graph itself,
// as new labels, instead of sending them after it. New labels are appended after a
// part's own labels, in this order:
//
//     vertex       the data's labels; Lambda (an instance); beta (a bridge)
//     undirected   the data's labels; one port per pattern vertex; one
//                  pattern-edge label per undirected pattern edge (if the part is
//                  multi-labeled); one vertex-label copy per vertex label (if the
//                  vertices are multi-labeled and the data has undirected edges)
//     directed     the data's labels; one tail port and then one head port per
//                  pattern vertex; one pattern-edge label per directed pattern
//                  edge (if multi-labeled); vertex-label copies (if the vertices
//                  are multi-labeled and the data has only directed edges)
//
// An edge at a Lambda vertex carries the ports of the pattern vertices it was
// attached to. When an edge meets several instances on one side at different
// pattern vertices, it goes to a new bridge vertex instead, joined to each
// instance by one edge with that instance's ports. Labels an instance has beyond
// the pattern's go on a loop at its Lambda vertex. See the Python module
// itgm.compression.ports for the details.
#pragma once

#include <map>
#include <optional>
#include <utility>

#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm::compression {

// Where each block of new labels starts. A block that is not used is nullopt or
// missing.
struct PortLayout {
	int bridge = 0;                             // the vertex label beta
	std::map<Part, int> edge_base;              // the first new label of each edge part
	std::map<Part, int> ports;                  // the (tail) ports
	std::optional<int> head_ports;              // the head ports
	std::optional<std::pair<Part, int>> copies; // the vertex-label copies
	// Pattern edge k's part and label.
	std::map<int, std::pair<Part, int>> pattern_edge_index;
	Alphabets alphabets;

	// The layout for data of type t with content type content; lam is the label
	// Lambda.
	static PortLayout of(const GraphType& t, const GraphType& content,
	                     const Alphabets& a, const Graph& pattern, int lam);
	// The type of the compressed graph: every edge part present in t becomes
	// multi-labeled.
	static GraphType compressed_type(GraphType t);

	// The port label of pattern vertex x (as a head, for head).
	int port(Part part, int x, bool head = false) const {
		return (head ? *head_ports : ports.at(part)) + x;
	}
};

} // namespace itgm::compression

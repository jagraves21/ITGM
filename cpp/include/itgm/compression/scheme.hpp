// itgm/compression/scheme.hpp -- compression modes, and what the sender and the
// receiver agree on.
//
// A Scheme is everything both sides know before a compressed graph is sent: the
// data graph's type and alphabets, the pattern, and the mode. It fixes the
// compressed graph's alphabets and type. In every mode the compressed graph's
// vertices are labeled, and each instance becomes a vertex with the new label
// Lambda, appended after the data's vertex labels.
#pragma once

#include <optional>
#include <string>

#include "itgm/compression/ports.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm::compression {

// How compression treats the edges at an instance.
enum class Mode {
	// Lossy. Edges that end up identical merge into one unless the data type allows
	// parallel edges, and loops are dropped unless it allows loops.
	collapsing,
	// Lossy, but every edge is kept: the compressed graph is a multigraph with
	// loops.
	non_collapsing,
	// The non-collapsing graph, plus the attachments: where each edge was attached
	// inside each instance, and any labels beyond the pattern's.
	lossless,
	// Lossless too, with the attachments written into the compressed graph as new
	// labels (see ports.hpp).
	lossless_ports,
};

// All modes, in the order the tools list them.
inline constexpr Mode modes[] = {Mode::collapsing, Mode::non_collapsing, Mode::lossless,
                                 Mode::lossless_ports};

// "collapsing", "non-collapsing", "lossless" or "lossless-ports".
const char* mode_name(Mode mode);
// The mode named name; throws CompressionError for an unknown name.
Mode mode_from_name(const std::string& name);
// Whether the data graph can be rebuilt.
inline bool is_lossless(Mode mode) {
	return mode == Mode::lossless || mode == Mode::lossless_ports;
}

// The agreed-on settings of one compression.
struct Scheme {
	// content is the content type (see header.hpp); it defaults to data_type, for
	// data that uses everything its type allows.
	Scheme(Graph pattern, const GraphType& data_type, const Alphabets& alphabets,
	       Mode mode = Mode::lossless,
	       const std::optional<GraphType>& content = std::nullopt);

	GraphType data_type;
	Alphabets alphabets;
	Graph pattern;
	Mode mode;
	GraphType content;
	// The label Lambda of the vertices that stand for instances.
	int lam;
	// The port labels (lossless-ports mode only).
	std::optional<PortLayout> ports;
	Alphabets compressed_alphabets;
	// The compressed graph's type. Collapsing compression adds parallel edges to it
	// when edges with different labels end up parallel.
	GraphType compressed_type;

	// A data vertex's labels in the compressed graph, and back.
	IntSet view_vertex_labels(const IntSet& labels) const;
	IntSet unview_vertex_labels(const IntSet& labels) const;
	// A data edge's own labels in the compressed graph (label 0 for an unlabeled
	// part that ports make labeled), and back.
	IntSet view_edge_labels(Part part, const IntSet& labels) const;
	IntSet unview_edge_labels(Part part, const IntSet& labels) const;
	// Whether instances may carry more labels than the pattern in part.
	bool multi_labeled(Part part) const {
		return content.labeling(part) == Labeling::multi;
	}
};

} // namespace itgm::compression

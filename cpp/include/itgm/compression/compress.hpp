// itgm/compression/compress.hpp -- compressing a graph by disjoint instances of a
// pattern.
//
// Every mode replaces each instance with one new vertex labeled Lambda and removes
// the instance's edges; the other edges at the instance's vertices are moved to the
// new vertex. The modes differ in what else happens (see Mode in scheme.hpp).
#pragma once

#include <optional>
#include <vector>

#include "itgm/compression/attachments.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/compression/scheme.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::compression {

// Settings of compress.
struct CompressOptions {
	Mode mode = Mode::lossless;
	// The data's type, which fixes the compressed graph's type; it defaults to the
	// data's minimal type.
	std::optional<GraphType> graph_type;
	// Whether to check the pattern and the instances. Without it, only check_shapes is
	// called, and the results for bad ones mean nothing.
	bool check = true;
};

// The result of compress.
struct Compressed {
	// The compressed graph: the data vertices outside every instance, in order, then
	// one Lambda vertex per instance, in order, then any bridge vertices.
	Graph graph;
	// The type its code uses.
	GraphType graph_type;
	Scheme scheme;
	// Where each edge was attached inside the instances (lossless mode only).
	std::optional<Attachments> attachments;
	// The compressed vertex that each data vertex became.
	std::vector<int> vertex_map;
	// For each vertex of decompress()'s result, the data vertex it is.
	std::vector<int> original_order;

	// The data graph rebuilt, numbered as original_order says. Throws
	// CompressionError in the lossy modes.
	Graph decompress() const;
};

// Compresses data by disjoint instances of pattern. Throws CompressionError if they
// do not fit.
Compressed compress(const Graph& data, const Graph& pattern,
                    const std::vector<Instance>& instances,
                    const CompressOptions& options = {});

} // namespace itgm::compression

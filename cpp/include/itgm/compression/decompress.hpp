// itgm/compression/decompress.hpp -- rebuilding a data graph from a losslessly
// compressed graph and the pattern.
//
// Every Lambda vertex is replaced by a copy of the pattern, and the attachments (or
// the port labels) say which of the copy's vertices each edge at it was attached
// to. The rebuilt graph's vertices are the compressed graph's other vertices, in
// order, then one block of pattern vertices per Lambda vertex, in order.
#pragma once

#include <optional>

#include "itgm/compression/attachments.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm::compression {

// Rebuilds the data graph. attachments is nullopt for a graph compressed with port
// labels (the lossless-ports mode). pattern, data_type and alphabets must be the
// ones the graph was compressed with. content is the data's content type
// (Scheme::content), needed only when data_type allows more than the data uses.
// Throws CompressionError if graph and attachments do not fit them.
Graph decompress(const Graph& graph, const std::optional<Attachments>& attachments,
                 const Graph& pattern, const GraphType& data_type,
                 const Alphabets& alphabets,
                 const std::optional<GraphType>& content = std::nullopt);

} // namespace itgm::compression

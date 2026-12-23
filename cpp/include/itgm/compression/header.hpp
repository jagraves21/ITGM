// itgm/compression/header.hpp -- the header: what the data graph really contains,
// sent before the rest in both lossless modes.
//
// What an edge can be attached to, and whether an instance can have extra labels,
// depends on the data. The lossless modes first send one bit for each question
// below that the declared type leaves open, and use the answers (the content
// type) from then on, so the best pattern does not depend on the declared type:
//
// 1. Does the data have loops? (if the type allows them)
// 2. Does it have hyperedges? (if the type allows them)
// 3. Does any vertex have more than one label? (if vertices are multi-labeled)
// 4. Does any undirected edge? (if undirected edges are multi-labeled)
// 5. Does any directed edge? (if directed edges are multi-labeled)
// 6. Are all its edges directed? (lossless-ports only, if the type is mixed and
//    its vertices are multi-labeled)
#pragma once

#include <cstdint>

#include "itgm/codes/bits.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"

namespace itgm::compression {

// data_type without the features data does not use. Only what the header asks
// about is lowered.
GraphType content_type(const Graph& data, const GraphType& data_type);

// The number of header bits for data declared as data_type. ports says whether the
// mode is lossless-ports.
std::uint64_t header_length(const GraphType& data_type, bool ports);
void encode_header(codes::BitWriter& writer, const GraphType& data_type,
                   const GraphType& content, bool ports);
// Reads a header and returns the content type. A question that is not sent keeps
// the declared type's value.
GraphType decode_header(codes::BitReader& reader, const GraphType& data_type,
                        bool ports);

} // namespace itgm::compression

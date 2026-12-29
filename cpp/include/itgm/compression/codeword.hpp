// itgm/compression/codeword.hpp -- concrete codewords for compressed graphs.
//
// A compressed graph is sent with the code of its type and alphabets (see
// scheme.hpp). In both lossless modes a short header comes first (header.hpp). In
// the lossless mode the attachments come last, in the compressed graph's canonical
// order, so the receiver can rebuild the data graph with the pattern alone.
#pragma once

#include "itgm/codes/bits.hpp"
#include "itgm/codes/config.hpp"
#include "itgm/compression/compress.hpp"

namespace itgm::compression {

// The codeword of a compressed graph, with its attachments if lossless. Its length
// is compressed_length.
codes::Bits encode_compressed(const Compressed& compressed,
                              const codes::CodeConfig& config = {});

// Rebuilds the data graph from a lossless codeword made in mode (lossless or
// lossless_ports). The result is isomorphic to the data graph. Throws DecodeError
// or CompressionError for a bad codeword.
Graph decode_compressed(const codes::Bits& bits, const Graph& pattern,
                        const GraphType& data_type, const Alphabets& alphabets,
                        const codes::CodeConfig& config = {},
                        Mode mode = Mode::lossless);

// Reads one codeword from the front of reader, for codewords that follow each other.
Graph decode_compressed(codes::BitReader& reader, const Graph& pattern,
                        const GraphType& data_type, const Alphabets& alphabets,
                        const codes::CodeConfig& config = {},
                        Mode mode = Mode::lossless);

} // namespace itgm::compression

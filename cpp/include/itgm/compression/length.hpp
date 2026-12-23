// itgm/compression/length.hpp -- L(D | H) and the MDL score, from counts alone.
//
// Compression changes only the vertices of the instances and the edges at them, so
// the compressed graph's counts follow from the data graph's. Neither the
// compressed graph nor a canonical form is ever built.
#pragma once

#include <cstdint>
#include <utility>
#include <vector>

#include "itgm/codes/config.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/compress.hpp"

namespace itgm::compression {

// Settings of the functions that measure L(D | H).
struct LengthOptions : CompressOptions {
	codes::CodeConfig config;
};

// The counts and code type of the compressed graph, without building it.
std::pair<codes::GraphStats, GraphType>
compressed_stats(const Graph& data, const Graph& pattern,
                 const std::vector<Instance>& instances,
                 const CompressOptions& options = {});

// L(D | H): the codeword length of the compressed graph, plus the header in both
// lossless modes and the attachments in the lossless mode.
std::uint64_t compressed_length(const Graph& data, const Graph& pattern,
                                const std::vector<Instance>& instances,
                                const LengthOptions& options = {});
double theoretical_compressed_length(const Graph& data, const Graph& pattern,
                                     const std::vector<Instance>& instances,
                                     const LengthOptions& options = {});

// The MDL score of a pattern. Exact lengths are whole numbers, which a double
// holds exactly up to 2^53.
struct Score {
	double pattern = 0;      // L(H), with the data's code
	double data = 0;         // L(D | H)
	double uncompressed = 0; // L(D), for comparison

	double total() const {
		return pattern + data;
	}
	// total / uncompressed: below 1 when the pattern compresses the data.
	double ratio() const {
		return total() / uncompressed;
	}
};

// L(H) + L(D | H), with L(D) for comparison. The pattern and the data are both sent
// with the code of the data's type and alphabets.
Score mdl_score(const Graph& data, const Graph& pattern,
                const std::vector<Instance>& instances,
                const LengthOptions& options = {});
Score theoretical_mdl_score(const Graph& data, const Graph& pattern,
                            const std::vector<Instance>& instances,
                            const LengthOptions& options = {});

} // namespace itgm::compression

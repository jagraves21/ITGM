// itgm/compression/find.hpp -- finding the instances of a pattern in a graph.
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "itgm/compression/instances.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::compression {

// The default limit of find_instances, in instances.
inline constexpr std::uint64_t find_limit = 1'000'000;

// Every instance of pattern in data, sorted by vertices and edges.
//
// Instances may overlap; select_instances chooses which to compress by. Laying the
// pattern over the same vertices and edges in another way gives the same instance,
// and the first way (by vertex and edge numbers) is returned. The exception is
// multi-labeled data, where the ways can leave different extra labels and so differ
// in length: there every way is returned.
//
// Throws CompressionError if the pattern does not fit the data's type and
// alphabets, or if there are more than limit instances (nullopt for no limit).
std::vector<Instance> find_instances(const Graph& data, const Graph& pattern,
                                     std::optional<std::uint64_t> limit = find_limit);

// How many instances there are, counting those on the same vertices and edges once.
std::size_t count_distinct(const std::vector<Instance>& instances);

// The instance of pattern on data vertices (one per pattern vertex, in order), with
// its edges filled in. Throws CompressionError if there is none, or if parallel
// edges leave more than one choice.
Instance complete_instance(const Graph& data, const Graph& pattern,
                           const std::vector<int>& vertices);

} // namespace itgm::compression

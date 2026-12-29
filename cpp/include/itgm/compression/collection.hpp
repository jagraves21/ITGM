// itgm/compression/collection.hpp -- compressing a collection of graphs by one
// pattern, and L(D | H).
//
// The pattern is sent once. Each graph is then either compressed by its own disjoint
// instances of the pattern, or sent with the ordinary graph code, whichever helps. A
// list at the start says which graphs are compressed. See "Collections of Graphs" in
// docs/theory/compression.md for why the list is worth its bits.
//
// The codeword of N graphs is, in order:
//
// 1. in the lossless modes, the collection header: which features of the declared type
//    the graphs really use (see used_type). Everything after it is coded with that
//    type;
// 2. how many graphs are compressed, in U_(N+1), and which ones, as a subset;
// 3. the codeword of each graph.
//
// The receiver knows N. A collection of one graph has neither the header nor the list:
// it is compressed exactly as that graph alone.
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "itgm/codes/bits.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/graphs/dataset.hpp"

namespace itgm::compression {

// The instances in each graph of a collection.
using InstanceLists = std::vector<std::vector<Instance>>;

// Throws GraphError if a part is labeled in some of the graphs and unlabeled in others,
// which no type allows. Every function here that takes a collection calls it.
void check_labels(const Dataset& data);

// data_type without the features that no graph of data uses: what the collection header
// sends. A multi-labeled part becomes single-labeled if no element has more labels, and
// a part that the directedness then rules out becomes unlabeled.
GraphType used_type(const Dataset& data, const GraphType& data_type);

// The bits that say which m of n graphs are compressed. A single graph needs none.
// Throws CompressionError unless m <= n.
std::uint64_t list_length(std::uint64_t n, std::uint64_t m);
double theoretical_list_length(std::uint64_t n, std::uint64_t m);

// Every instance of pattern in each graph, as find_instances lists them. limit is for
// all graphs together. Throws CompressionError if there are more, or if the pattern
// does not fit the type of the collection.
InstanceLists find_in_collection(const Dataset& data, const Graph& pattern,
                                 std::optional<std::uint64_t> limit = find_limit);

// The result of select_in_collection.
struct CollectionSelection {
	// The chosen instances in each graph, which are disjoint; none in a graph that is
	// not compressed.
	InstanceLists instances;
	// The graphs to compress, in increasing order. One of them can be without
	// instances, when a list with that graph on it is shorter.
	std::vector<int> compressed;
	// L(D | H) when compressing by them, in bits: a whole number unless theoretical.
	double length = 0;
	// The weakest method that found the instances of a graph (never auto_).
	Method method = Method::greedy;
	// Whether they are proven to be a best choice for the objective.
	bool optimal = false;
};

// Chooses disjoint instances in each graph, and which graphs to compress.
//
// instances has the instances of each graph, which may overlap. They are chosen in each
// graph by itself, as select_instances does with the same options; options.limit is for
// each graph. Then the graphs are chosen that make L(D | H) shortest, which is always
// the best choice for the instances found. With the objective size, every graph with an
// instance is compressed.
CollectionSelection select_in_collection(const Dataset& data, const Graph& pattern,
                                         const InstanceLists& instances,
                                         const SelectOptions& options = {});

// In the functions below, instances has the disjoint instances to compress each graph
// by, and compressed says which graphs are compressed: by default, those with
// instances.

// L(D | H) of a collection: the header, the list of compressed graphs, and every graph.
std::uint64_t
collection_length(const Dataset& data, const Graph& pattern,
                  const InstanceLists& instances,
                  const std::optional<std::vector<int>>& compressed = std::nullopt,
                  const LengthOptions& options = {});
double theoretical_collection_length(
    const Dataset& data, const Graph& pattern, const InstanceLists& instances,
    const std::optional<std::vector<int>>& compressed = std::nullopt,
    const LengthOptions& options = {});

// L(H) + L(D | H) of a collection, with L(D) for comparison. L(D) is the length of
// every graph with the ordinary code. In the lossless modes it includes the collection
// header too, so that what the header saves does not count for the pattern.
Score collection_score(const Dataset& data, const Graph& pattern,
                       const InstanceLists& instances,
                       const std::optional<std::vector<int>>& compressed = std::nullopt,
                       const LengthOptions& options = {});
Score theoretical_collection_score(
    const Dataset& data, const Graph& pattern, const InstanceLists& instances,
    const std::optional<std::vector<int>>& compressed = std::nullopt,
    const LengthOptions& options = {});

// The codeword of a compressed collection. Its length is collection_length.
codes::Bits
encode_collection(const Dataset& data, const Graph& pattern,
                  const InstanceLists& instances,
                  const std::optional<std::vector<int>>& compressed = std::nullopt,
                  const LengthOptions& options = {});

// Rebuilds the count graphs of a collection from a lossless codeword made in mode
// (lossless or lossless_ports). Each graph is isomorphic to the one it was made from,
// and they are in the same order. Throws DecodeError or CompressionError for a bad
// codeword.
std::vector<Graph> decode_collection(const codes::Bits& bits, std::uint64_t count,
                                     const Graph& pattern, const GraphType& data_type,
                                     const Alphabets& alphabets,
                                     const codes::CodeConfig& config = {},
                                     Mode mode = Mode::lossless);

} // namespace itgm::compression

// itgm/compression/detail/collection.hpp -- parts of L(D | H) of a collection, which
// the search for patterns works out in its own order.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "itgm/graphs/graph_type.hpp"

namespace itgm::compression::detail {

// The bits of the collection header.
double collection_header_length(const GraphType& declared, bool theoretical);

// The bits of the list when 0, 1, ..., n of n graphs are compressed.
std::vector<double> list_lengths(std::uint64_t n, bool theoretical);

// A graph that can be compressed.
struct Listable {
	int graph = 0;
	double saved = 0; // the bits that compressing it saves
	std::size_t instances = 0;
	bool forced = false; // whether it is always compressed
};

// The graphs to compress so that everything together is shortest, in increasing order.
// The lengths of all graphs with the ordinary code add up to plain, and lists has the
// list_lengths.
//
// Only the number of listed graphs changes the length of the list, so for each number
// the best choice is the graphs that save the most.
std::vector<int> choose_graphs(double plain, const std::vector<double>& lists,
                               const std::vector<Listable>& candidates);

} // namespace itgm::compression::detail

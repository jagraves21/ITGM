// itgm/compression/detail/symmetry.hpp -- choosing one of the equivalent ways to lay a
// symmetric pattern over an instance (not public API).
//
// A pattern can be laid over the same data vertices and edges in as many ways as it has
// automorphisms, which can be a factorial number: a star with 6 equal leaves fits each
// of its instances in 720 ways. first_way gives conditions that exactly one of them
// meets, the one whose data vertices come first when they are listed by pattern vertex,
// so a search can leave the others early. docs/theory/compression.md proves that the
// conditions do this.
#pragma once

#include <utility>
#include <vector>

#include "itgm/graphs/graph.hpp"

namespace itgm::compression::detail {

// The classes of vertices of which any two can be swapped: swapping them, and nothing
// else, is an automorphism. Each is sorted, and those of one are left out.
std::vector<std::vector<int>> twins(const Graph& pattern);

// Pairs (x, y) of pattern vertices such that, of all the ways f to lay the pattern over
// the same data vertices and edges, only the first one has f[x] < f[y] for every pair.
// The data must not be multi-labeled.
std::vector<std::pair<int, int>> first_way(const Graph& pattern);

} // namespace itgm::compression::detail

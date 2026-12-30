// itgad/detail/key.hpp -- comparing graphs up to isomorphism (not public API).
#pragma once

#include <tuple>
#include <utility>
#include <vector>

#include "itgm/graphs/graph.hpp"

namespace itgad::detail {

// A canonical graph, to compare graphs by: the labels of its vertices, and for each
// edge whether it is directed, its tail, its head or vertices, and its labels.
using Key =
    std::pair<std::vector<itgm::IntSet>,
	          std::vector<std::tuple<bool, itgm::IntSet, itgm::IntSet, itgm::IntSet>>>;

// Two graphs have the same key exactly when they are isomorphic, labels included.
Key graph_key(const itgm::Graph& g);

} // namespace itgad::detail

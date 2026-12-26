// itgm/codes/canonical.hpp -- canonical forms of a graph: the vertex and edge
// order its codeword uses.
//
// Any canonical form gives a valid code, and codeword lengths never depend on it.
// Two are provided, chosen with CodeConfig::canonical_form:
//
// refined (the default)
//     An individualization-refinement search in the style of nauty, run on each
//     connected component: partition refinement with splitter cells on the
//     incidence structure, then each vertex of the first vertex cell with more
//     than one member is tried in turn. The leaf with the smallest certificate
//     wins; automorphisms found along the way prune the search. The components
//     are ordered by their certificates.
//
// lexmin
//     The thesis's canonical form: the order that minimizes the incidence matrix
//     (row by row, cells ordered -1 < 0 < +1 < +-1), then the vertex label sets,
//     then the undirected and the directed edge label sets. Exponential on graphs
//     with many vertices that look alike, so for small graphs only.
//
// Both follow the Python implementation step by step, so they give the same
// codewords.
#pragma once

#include <string>
#include <utility>
#include <vector>

#include "itgm/graphs/graph.hpp"

namespace itgm::codes {

enum class CanonicalForm { refined, lexmin };

inline constexpr CanonicalForm canonical_forms[] = {CanonicalForm::refined,
                                                    CanonicalForm::lexmin};

// "refined" or "lexmin".
const char* canonical_form_name(CanonicalForm form);
// The form named name; throws CodeError for an unknown name.
CanonicalForm canonical_form_from_name(const std::string& name);

// order.first[i] is the vertex in row i and order.second[j] the edge in column
// j; undirected edges come first.
using Order = std::pair<std::vector<int>, std::vector<int>>;

Order refined_order(const Graph& g);
Order lexmin_order(const Graph& g);
Order canonical_order(const Graph& g, CanonicalForm form = CanonicalForm::refined);

// g with vertex vertex_order[i] renamed i, and its edges in edge_order.
Graph relabel(const Graph& g, const std::vector<int>& vertex_order,
              const std::vector<int>& edge_order);
// The canonical form of g: vertices renumbered, edges in column order.
Graph canonical_graph(const Graph& g, CanonicalForm form = CanonicalForm::refined);
// Whether g and h are isomorphic, labels included. Alphabet sizes are ignored.
bool is_isomorphic(const Graph& g, const Graph& h);

// Automorphisms of g that generate all of them, as vertex permutations: a sends
// vertex v to a[v]. There can be a factorial number of automorphisms, but the refined
// search finds few generators, the same ones and in the same order as in Python, where
// the reason why they suffice is explained.
std::vector<std::vector<int>> automorphism_generators(const Graph& g);

} // namespace itgm::codes

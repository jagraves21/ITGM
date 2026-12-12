// itgm/io/native.hpp -- the native graph file format (.itgm).
//
// A line-based text format that stores integer labels only:
//
//     itgm graph 1
//     alphabets 2 2 1
//     graph 4
//     v 0 0
//     v 1 1
//     v 2 1
//     v 3 0 1
//     u 0 1 : 0
//     d 0 1 -> 2 3 : 0
//
// * The header is "itgm graph 1" (one graph) or "itgm dataset 1" (a collection).
// * "alphabets <v> <u> <d>" is optional and comes before the first graph; when
//   absent, each size is the largest label of that part in the file plus one.
// * "graph <n>" starts a graph with vertices 0 .. n-1.
// * "v <i> <labels...>" gives the labels of vertex i. Vertex lines are left out
//   when vertices are unlabeled; otherwise every vertex has one, in order.
// * "u <vertices...> [: <labels...>]" is an undirected (hyper)edge.
// * "d <tail...> -> <head...> [: <labels...>]" is a directed (hyper)edge.
// * # starts a comment; blank lines are ignored. Edges keep their order.
//
// Label names live in a separate .labels file (itgm/io/label_maps.hpp).
#pragma once

#include <iosfwd>
#include <optional>
#include <string>

#include "itgm/graphs/dataset.hpp"

namespace itgm::io {

// Reads a Dataset from a .itgm file; labels, when given, is a .labels file with
// the label maps.
Dataset read_dataset(const std::string& path,
                     const std::optional<std::string>& labels = std::nullopt);
Dataset read_dataset(std::istream& in, const std::string& name = "<stream>",
                     const std::optional<std::string>& labels = std::nullopt);
// Reads the one graph in a .itgm file (either header is accepted).
Graph read_graph(const std::string& path);

// The .itgm text of a dataset.
std::string format_dataset(const Dataset& data);
// Writes a dataset; labels, when given, receives its label maps as a .labels
// file. Alphabets are always written, so reading the file back gives an equal
// dataset.
void write_dataset(const Dataset& data, const std::string& path,
                   const std::optional<std::string>& labels = std::nullopt);
void write_dataset(const Dataset& data, std::ostream& out,
                   const std::optional<std::string>& labels = std::nullopt);
void write_graph(const Graph& g, const std::string& path);

} // namespace itgm::io

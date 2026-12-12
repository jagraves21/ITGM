// itgm/io/formats.hpp -- readers and writers for foreign graph formats.
//
// SUBDUE (.g)
//     "v <id> <label>" adds a vertex (ids from 1 in each graph);
//     "u <a> <b> <label>" is an undirected edge, "d <a> <b> <label>" a directed
//     edge, and "e <a> <b> <label>" is directed (as in SUBDUE) unless
//     e_directed is false. "XP" starts a positive example and "XN" a negative
//     one; a file with neither holds one graph. Labels are single tokens or
//     quoted strings; % starts a comment.
//
// gSpan / FSG transactions
//     "t # <id>" starts a graph (a final "t # -1" is ignored), "v <id> <label>"
//     adds a vertex (ids from 0), "e <a> <b> <label>" an undirected edge.
//
// Edge lists (SNAP, KONECT)
//     "<a> <b>" or "<a> <b> <label>" per line, separated by whitespace or
//     commas; # and % start comments. Vertex ids may be any tokens; they become
//     0 .. n-1 in order of first appearance.
//
// TU Dortmund datasets (MUTAG, PROTEINS, ...)
//     A folder DS with DS_A.txt, DS_graph_indicator.txt and, optionally,
//     DS_node_labels.txt and DS_edge_labels.txt. Read only.
//
// Label names read from these formats are strings, numbered in order of first
// appearance. GraphML and GML need networkx and are only in the Python tools.
#pragma once

#include <iosfwd>
#include <string>

#include "itgm/graphs/dataset.hpp"

namespace itgm::io {

Dataset read_subdue(const std::string& path, bool e_directed = true,
                    bool negative = false);
Dataset read_subdue(std::istream& in, const std::string& name = "<stream>",
                    bool e_directed = true, bool negative = false);
// A collection is written as positive examples (XP). Edges are written as u or
// d. Elements of an unlabeled part get the label unlabeled. Throws
// GraphTypeError for hyperedges and multi-labels.
std::string format_subdue(const Dataset& data, const std::string& unlabeled = "0");
void write_subdue(const Dataset& data, const std::string& path,
                  const std::string& unlabeled = "0");
void write_subdue(const Dataset& data, std::ostream& out,
                  const std::string& unlabeled = "0");

Dataset read_gspan(const std::string& path);
Dataset read_gspan(std::istream& in, const std::string& name = "<stream>");
// Graphs must be undirected, without hyperedges, and at most single-labeled.
std::string format_gspan(const Dataset& data, const std::string& unlabeled = "0");
void write_gspan(const Dataset& data, const std::string& path,
                 const std::string& unlabeled = "0");
void write_gspan(const Dataset& data, std::ostream& out,
                 const std::string& unlabeled = "0");

Dataset read_edgelist(const std::string& path, bool directed = false);
Dataset read_edgelist(std::istream& in, const std::string& name = "<stream>",
                      bool directed = false);
// One graph, undirected or directed (not mixed), without hyperedges or vertex
// labels, and at most single-labeled. Vertices without edges are lost.
std::string format_edgelist(const Dataset& data);
void write_edgelist(const Dataset& data, const std::string& path);
void write_edgelist(const Dataset& data, std::ostream& out);

// name defaults to the folder's name.
Dataset read_tudataset(const std::string& folder, const std::string& name = "");

} // namespace itgm::io

// itgm/io/instances.hpp -- the instance file format (.instances).
//
// An instance file lists instances of a pattern in a data graph, one per line:
//
//     itgm instances 1
//     i 0 1 2 3 : 1 2 3 4
//     i 7 8 9 10 : 10 11 12 13
//
// After i come the data vertices that play pattern vertices 0, 1, 2, ..., then ":"
// and the data edges that play pattern edges 0, 1, 2, .... Vertices and edges are
// numbered from 0, in the order of the graph files. The ":" and the edges can be
// left out if only one choice of edges fits. # starts a comment; blank lines are
// ignored.
#pragma once

#include <iosfwd>
#include <string>
#include <vector>

#include "itgm/compression/instances.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::io {

// Reads the instances of pattern in data. Edges that the file leaves out are filled
// in. Each instance is checked by itself, so instances may overlap. Throws
// FormatError, naming the line, for one that is not an instance.
std::vector<compression::Instance>
read_instances(const std::string& path, const Graph& data, const Graph& pattern);
std::vector<compression::Instance> read_instances(std::istream& in, const Graph& data,
                                                  const Graph& pattern,
                                                  const std::string& name = "<stream>");

// The .instances text of instances, with their edges.
std::string format_instances(const std::vector<compression::Instance>& instances);
void write_instances(const std::vector<compression::Instance>& instances,
                     const std::string& path);
void write_instances(const std::vector<compression::Instance>& instances,
                     std::ostream& out);

} // namespace itgm::io

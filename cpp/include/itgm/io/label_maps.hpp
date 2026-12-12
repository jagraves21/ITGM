// itgm/io/label_maps.hpp -- the label map file format (.labels).
//
// A label map file holds the names behind the integer labels of a dataset: up to
// three sections, one per part, each optional:
//
//     itgm labels 1
//     [vertex]
//     0 C
//     1 H
//     [undirected]
//     0 single bond
//
// Each entry is "<label> <name>"; the name is the rest of the line with
// surrounding whitespace trimmed. Labels in a section run 0, 1, 2, ... in order.
// Lines starting with # and blank lines are ignored.
#pragma once

#include <iosfwd>
#include <string>

#include "itgm/graphs/labels.hpp"

namespace itgm::io {

LabelMaps read_label_maps(const std::string& path);
LabelMaps read_label_maps(std::istream& in, const std::string& name = "<stream>");

// The .labels text of maps; parts without a map are left out. Throws GraphError
// if a name cannot be written or two names in one part are the same.
std::string format_label_maps(const LabelMaps& maps);
void write_label_maps(const LabelMaps& maps, const std::string& path);
void write_label_maps(const LabelMaps& maps, std::ostream& out);

} // namespace itgm::io

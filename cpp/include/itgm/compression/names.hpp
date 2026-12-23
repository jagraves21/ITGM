// itgm/compression/names.hpp -- names for a compressed graph's labels, so it can be
// saved and read.
#pragma once

#include "itgm/compression/scheme.hpp"
#include "itgm/graphs/labels.hpp"

namespace itgm::compression {

// Label maps for the graphs that scheme compresses to. The data's labels keep their
// names from label_maps, or are named by their numbers. The new labels are named as
// follows (a name that is already taken gets a ' appended):
//
//     (Greek Lambda)  a vertex that stands for an instance
//     bridge          a bridge vertex
//     port:x          the port of pattern vertex x on an undirected edge
//     tail:x, head:x  its ports on a directed edge's tail and head
//     edge:k          the label naming pattern edge k
//     label:NAME      the copy of the vertex label NAME
//
// All but the first occur only in the lossless-ports mode. An edge part with no new
// labels and no names gets no label map.
LabelMaps compressed_label_maps(const Scheme& scheme, const LabelMaps& label_maps = {});

} // namespace itgm::compression

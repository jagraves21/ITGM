// itgm/compression/attachments.hpp -- what lossless compression adds to the
// non-collapsing graph, sent after the compressed graph's codeword.
//
// Ends. For each edge of the compressed graph, in order, and each Lambda vertex on
// it (for a directed edge: each in its tail, then each in its head), in increasing
// vertex order: the set of pattern vertices the edge was attached to there, as its
// index among the N sets that the data allows at that end, in ceil(lg N) bits.
//
// Extra labels. For each Lambda vertex in increasing order, and each pattern
// vertex and then each pattern edge in a multi-labeled part that lacks some of its
// part's a labels: one bit saying whether the instance's element has labels beyond
// the pattern element's. If it has e of them, e - 1 follows in ceil(lg a) bits and
// then their rank among the C(a, e) sets of that size, in ceil(lg C(a, e)) bits.
#pragma once

#include <map>
#include <utility>
#include <vector>

#include "itgm/codes/bits.hpp"
#include "itgm/compression/scheme.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::compression {

// The Lambda vertices on one side of an edge, each with its pattern vertices,
// sorted by vertex.
using End = std::vector<std::pair<int, IntSet>>;

// The attachments of a compressed graph.
struct Attachments {
	// One End for each undirected edge of the compressed graph, and two (tail,
	// head) for each directed edge.
	std::vector<std::vector<End>> ends;
	// For a Lambda vertex: the labels each pattern vertex and then each pattern
	// edge had beyond the pattern's. Vertices without any are left out.
	std::map<int, std::vector<IntSet>> extra;

	// These attachments after codes::relabel with the same orders.
	Attachments renumbered(const std::vector<int>& vertex_order,
	                       const std::vector<int>& edge_order) const;

	friend bool operator==(const Attachments& a, const Attachments& b) {
		return a.ends == b.ends && a.extra == b.extra;
	}
	friend bool operator!=(const Attachments& a, const Attachments& b) {
		return !(a == b);
	}
};

// Writes the attachments of graph.
void encode_attachments(codes::BitWriter& writer, const Graph& graph,
                        const Attachments& attachments, const Scheme& scheme);
// Reads the attachments of graph.
Attachments decode_attachments(codes::BitReader& reader, const Graph& graph,
                               const Scheme& scheme);

namespace detail {

// The Lambda vertices of a compressed graph, in order.
std::vector<int> lam_vertices(const Graph& graph, const Scheme& scheme);

// Measures attachments. Lengths are whole numbers unless theoretical.
class AttachmentLengths {
public:
	AttachmentLengths(const Scheme& scheme, bool theoretical);

	// The bits of the ends of edges, whose attachments are ends.
	double ends(const std::vector<Edge>& edges,
	            const std::vector<std::vector<End>>& ends) const;
	// The bits of the extra labels of this many instances, of which those with any
	// are listed in extra.
	double extra(const std::map<int, std::vector<IntSet>>& extra,
	             std::size_t instances) const;

private:
	double bits_[3]; // one end: directed, undirected loop, other undirected
	std::vector<std::size_t> missing_;
	std::size_t flags_ = 0;
	bool theoretical_;
};

} // namespace detail

} // namespace itgm::compression

// itgad/extra_code.hpp -- a code for an extra edge at an instance of the norm.
//
// This is an addition to GBAD. Sender and receiver know the norm and the data's type
// and alphabets. A near match has at least one change, so no codeword of ChangeCode
// starts with 11, for no missing edge and no changed label. The codeword of an extra
// edge starts with it, and then has:
//
// 1. in a mixed graph, one bit for whether the edge is directed;
// 2. how many of its vertices are the norm's, in Elias delta, and which, as a subset;
// 3. the number of new vertices, plus 1, in Elias delta;
// 4. for a directed edge, the role of each of its vertices, the norm's first: tail,
// head
//    or, in a type with loops, both, in a fixed-length code;
// 5. the edge's labels, and then those of each new vertex: one label in a fixed-length
//    code, or how many there are in Elias delta and then which, as a subset.
#pragma once

#include <cstdint>

#include "itgm/codes/bits.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"
#include "itgm/graphs/labels.hpp"

#include "itgad/extra.hpp"

namespace itgad {

// The code for an extra edge at one norm, in data of one type with these alphabets.
class ExtraCode {
public:
	ExtraCode(const itgm::Graph& norm, const itgm::GraphType& type,
	          const itgm::Alphabets& alphabets);

	// The length of the codeword of an extra edge, in bits.
	std::uint64_t length(const Attachment& a) const;
	// The length without rounding up to whole bits.
	double theoretical_length(const Attachment& a) const;
	itgm::codes::Bits encode(const Attachment& a) const;
	// The extra edge of a codeword. Throws itgm::DecodeError.
	Attachment decode(const itgm::codes::Bits& bits) const;

private:
	std::uint64_t num_vertices_;
	itgm::GraphType type_;
	itgm::Alphabets alphabets_;
	std::uint64_t roles_;
	bool mixed_;
};

} // namespace itgad

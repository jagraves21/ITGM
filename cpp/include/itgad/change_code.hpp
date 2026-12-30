// itgad/change_code.hpp -- a code for the changes that turn the norm into a near match.
//
// This is an addition to GBAD, which counts changes instead. Sender and receiver know
// the norm and the data's type and alphabets. The codeword has:
//
// 1. the number of missing edges, plus 1, in Elias delta, and which edges they are, as
// a
//    subset of the norm's edges;
// 2. the number of changed labels, plus 1, in Elias delta, and which labels they are,
// as
//    a subset of the labels on what is left of the norm (its vertices first, then its
//    edges, each with its labels in order);
// 3. for each changed label in a single-labeled part, which of the other labels of the
//    alphabet is there instead, in a fixed-length code. In a multi-labeled part a label
//    can only be missing, so nothing is sent.
//
// The missing vertices are those that have lost every edge, so they are not sent. An
// extra edge has a code of its own, see extra_code.hpp.
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "itgm/codes/bits.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"
#include "itgm/graphs/labels.hpp"

#include "itgad/changes.hpp"

namespace itgad {

// The code for changes to one norm, in data of one type with these alphabets.
class ChangeCode {
public:
	ChangeCode(itgm::Graph norm, const itgm::GraphType& type,
	           const itgm::Alphabets& alphabets);

	// The length of the codeword of changes, in bits. Throws AnomalyError if they are
	// not changes of this norm.
	std::uint64_t length(const std::vector<Change>& changes) const;
	// The length without rounding up to whole bits.
	double theoretical_length(const std::vector<Change>& changes) const;
	itgm::codes::Bits encode(const std::vector<Change>& changes) const;
	// The changes of a codeword, in the order of changes_of. Throws itgm::DecodeError.
	std::vector<Change> decode(const itgm::codes::Bits& bits) const;

private:
	// A label on what is left of the norm.
	struct Slot {
		ChangeKind kind;
		int where;
		int label;
		itgm::Part part;
	};
	// A changed label: its slot, its place among the other labels, and how many of
	// those there are.
	struct Changed {
		std::uint64_t slot, value, others;
	};
	struct Split {
		std::vector<std::uint64_t> missing;
		std::uint64_t slots;
		std::vector<Changed> changed;
	};
	// Whether each vertex still has an edge that is not gone.
	std::vector<bool> kept(const std::vector<bool>& gone) const;
	std::vector<Slot> slots(const std::vector<bool>& gone) const;
	// How many labels can stand in for one of part, if one has to.
	std::optional<std::uint64_t> others(itgm::Part part) const;
	Split split(const std::vector<Change>& changes) const;

	itgm::Graph norm_;
	itgm::GraphType type_;
	itgm::Alphabets alphabets_;
};

} // namespace itgad

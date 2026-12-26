// itgm/mining/duplicates.hpp -- recognizing a pattern that the search has reached
// before.
//
// The same pattern can be built in several ways, by taking its steps in different
// orders. A DuplicateCheck keeps what it needs about the patterns of the size being
// built and says whether an extension gives one of them. Every check gives the same
// answers; they differ in time and memory. itgm.mining.duplicates in Python explains
// why each of them is right.
#pragma once

#include <memory>
#include <optional>
#include <string>

#include "itgm/mining/extend.hpp"

namespace itgm::mining {

// How to recognize a pattern.
enum class Duplicates {
	// Picks smallest or backward for each new pattern, whichever should take less time.
	auto_,
	// Compares canonical forms.
	canonical,
	// Tests the new pattern against the known patterns with the same counts, labels and
	// degrees, one at a time.
	isomorphism,
	// Compares the patterns' smallest instances.
	smallest,
	// Looks up one instance of the new pattern among all the instances of the known
	// ones.
	lookup,
	// Takes one step back from an instance of each known pattern, and looks up what is
	// left among the instances of the pattern being extended.
	backward,
};

inline constexpr Duplicates duplicate_checks[] = {
    Duplicates::auto_,    Duplicates::canonical, Duplicates::isomorphism,
    Duplicates::smallest, Duplicates::lookup,    Duplicates::backward};

// "auto", "canonical", "isomorphism", "smallest", "lookup" or "backward".
const char* duplicates_name(Duplicates duplicates);
// Throws MiningError for an unknown name.
Duplicates duplicates_from_name(const std::string& name);

// The patterns of one size found so far, numbered 0, 1, 2, ... in the order they were
// added.
//
// For each pattern being extended, the search calls start. For each of its extensions
// it calls find, and if that gives nothing, collects the instances and calls add. That
// includes patterns that the search then drops, so that they are not built again.
class DuplicateCheck {
public:
	virtual ~DuplicateCheck() = default;

	// Get ready for the extensions of parent.
	virtual void start(const Parent& /*parent*/) {}
	// The number of the pattern, or nothing if it is new as far as can be told without
	// its instances. A check that can tell may already remember it.
	virtual std::optional<int> find(const Extension& extension) = 0;
	// The number of a pattern that find did not know, given all its instances. If it is
	// new, it gets the next number.
	virtual int add(const Extension& extension, const InstanceList& instances);

	// How many patterns are known.
	int count() const {
		return count_;
	}

protected:
	// Keep what is needed to recognize a new pattern.
	virtual void remember(const Extension& /*extension*/,
	                      const InstanceList& /*instances*/, int /*number*/) {}

	int count_ = 0;
};

// A new check. many is from how many steps auto_ asks the backward check first.
std::unique_ptr<DuplicateCheck> make_check(Duplicates duplicates, std::size_t many = 5);

} // namespace itgm::mining

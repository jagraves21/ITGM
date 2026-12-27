// itgm/mining/detail/waiting.hpp -- which pattern a search that extends one at a time
// takes next. itgm.mining.waiting in Python describes the three ways.
#pragma once

#include <cstddef>
#include <memory>
#include <optional>
#include <set>
#include <vector>

#include "itgm/mining/miner.hpp"
#include "itgm/mining/settings.hpp"
#include "itgm/mining/state.hpp"

namespace itgm::mining::detail {

// Where a pattern stands. Lower is better.
struct Rank {
	double unimportance; // 0 without an importance function
	double mdl;
	int size;
	std::vector<int> smallest;

	explicit Rank(const Ranked& x)
	    : Rank(x.pattern.importance, x.pattern.mdl(), x.pattern.size, x.smallest) {}
	explicit Rank(const FoundPattern& x)
	    : Rank(x.importance, x.mdl, x.size, x.smallest) {}
	Rank(std::optional<double> importance, double mdl, int size,
	     std::vector<int> smallest);

	friend bool operator<(const Rank& a, const Rank& b);
};

// A pattern to be extended.
struct Item {
	Rank rank; // by its first score
	Known known;
	int size;
	std::size_t num_instances;

	friend bool operator<(const Item& a, const Item& b) {
		if (a.rank < b.rank || b.rank < a.rank) {
			return a.rank < b.rank;
		}
		return a.known.id < b.known.id;
	}
};

// The patterns that are still to be extended.
class Waiting {
public:
	virtual ~Waiting() = default;

	// Whether add needs the children.
	virtual bool needs_children() const {
		return false;
	}
	virtual std::size_t size() const = 0;
	// Adds the patterns found in a step, best first. children are the IDs of all
	// patterns that came from parent, those found before included. Without a parent,
	// they are single vertices or edges.
	virtual void add(std::vector<Item> items, std::optional<int> parent,
	                 const std::set<int>& children) = 0;
	// The pattern to extend next. It stays the same until it is taken.
	virtual Item& next() = 0;
	// Removes the next pattern.
	virtual Item take() = 0;
	// The pattern that was taken last is not extended.
	virtual void left_out(int /*id*/) {}

	// The patterns, in an order that restore takes.
	virtual std::vector<const Item*> items() const = 0;
	// What a random search needs to go on, besides the patterns.
	virtual std::optional<Walks> walks() const {
		return std::nullopt;
	}
	// Goes on where another one was. found are all patterns by ID.
	virtual void restore(std::vector<Item> items,
	                     const std::vector<FoundPattern>& found,
	                     const std::optional<Walks>& walks) = 0;
};

// What a search with these settings, which are complete, starts with.
std::unique_ptr<Waiting> waiting_for(const Settings& settings);

} // namespace itgm::mining::detail

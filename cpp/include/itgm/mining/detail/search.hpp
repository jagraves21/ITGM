// itgm/mining/detail/search.hpp -- what the parts of Miner share: miner.cpp has the
// searches that go on one size at a time, and ordered.cpp those that extend one pattern
// at a time.
#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <unordered_set>
#include <vector>

#include "itgm/errors.hpp"
#include "itgm/mining/detail/waiting.hpp"
#include "itgm/mining/duplicates.hpp"
#include "itgm/mining/miner.hpp"

namespace itgm::mining {

// The data and the settings as a miner uses them.
struct Miner::Prepared {
	Prepared(Dataset given, const Settings& wanted, const Hooks& hooks);

	std::shared_ptr<const Dataset> data;
	Settings settings;
};

namespace detail {

// The best k patterns, best first.
std::vector<Ranked> best_of(const std::vector<Ranked>& items, std::size_t k);

void sort_by_id(std::vector<MinedPattern>& patterns);

// The watch function stopped the search inside a step.
struct StoppedWithin {};

// The patterns of one size that can be among the best.
//
// The first `again` of them, by their first score, count with their second one. `spare`
// more are kept: if the user's importance ranks the others lower after the second
// stage, one of these can be among the best.
class Shortlist {
public:
	Shortlist(std::size_t again, std::size_t spare)
	    : again_(again), room_(again + spare) {}

	bool contains(int id) const {
		return ids_.count(id) != 0;
	}
	// Adds a pattern, and scores it with `again` if it is good enough. Returns the ID
	// of a pattern that has no room left, which can be the new one.
	std::optional<int> add(const Ranked& x,
	                       const std::function<Ranked(const Ranked&)>& again);
	// Adds the next best pattern of another shortlist.
	void put(Ranked first, std::optional<Ranked> second);
	// The patterns with both scores, best first by the first one.
	std::vector<SearchState::Scored> both() const;
	// The patterns that count with their second score.
	std::vector<const Ranked*> second() const;
	// All of them, with the scores that count.
	std::vector<const Ranked*> all() const;

private:
	struct Item {
		Rank rank; // by the first score
		Ranked first;
		std::optional<Ranked> second;
	};

	std::size_t again_;
	std::size_t room_;
	std::vector<Item> items_; // best first
	std::unordered_set<int> ids_;
};

} // namespace detail

// The patterns found in a step, which have the same size.
struct Miner::NewLevel {
	std::vector<Known> known;
	std::vector<Ranked> ranked;
	std::set<Link> links;
	std::size_t extended = 0;
};

// The patterns of one size that were built so far.
struct Miner::Built {
	std::unique_ptr<DuplicateCheck> check;
	// The ID of each pattern that the check knows, or nothing if it was dropped.
	std::vector<std::optional<int>> ids;
	// The IDs, or nothing, of the patterns that the check does not know, by the keys of
	// their smallest instances: the initial patterns, and those that were found before
	// the search was stopped and resumed.
	std::map<std::vector<int>, std::optional<int>> before;
};

// Marks the miner as busy while it lives.
class Miner::Busy {
public:
	explicit Busy(std::atomic<bool>& busy) : busy_(busy) {
		if (busy_.exchange(true)) {
			throw MiningError("the search is busy: a step has not returned yet");
		}
	}
	~Busy() {
		busy_ = false;
	}
	Busy(const Busy&) = delete;
	Busy& operator=(const Busy&) = delete;

private:
	std::atomic<bool>& busy_;
};

// What a search that extends one pattern at a time knows besides its Checkpoint, whose
// best and last patterns and links it does not use, and whose patterns have their first
// scores.
struct Miner::Ordered {
	explicit Ordered(const Settings& settings)
	    : waiting(detail::waiting_for(settings)) {}

	std::unique_ptr<detail::Waiting> waiting;
	std::unordered_set<int> ids; // of the waiting patterns
	std::uint64_t held = 0;      // how many instances those have together
	std::map<int, Built> built;  // by size
	std::map<int, detail::Shortlist> shortlists;
	std::set<Link> links;
	std::size_t extended = 0;
	std::size_t skipped = 0;
	bool starting = true; // the first step is still to be done, or to be finished
	bool failed = false;
	std::vector<FoundPattern> found; // every pattern, if the search can be resumed
};

} // namespace itgm::mining

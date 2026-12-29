// itgm/mining/hooks.hpp -- the user's own functions: ranking, filtering and watching a
// search.
//
// A search always scores its patterns by L(H) + L(D | H) as well, so the reported
// lengths mean the same with and without these functions.
#pragma once

#include <functional>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "itgm/compression/instances.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/mining/result.hpp"
#include "itgm/mining/scoring.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

class Miner;

// What to do with a pattern.
enum class Verdict {
	// Report it if it is among the best, and extend it.
	keep,
	// Never report it, but extend it.
	hide,
	// Neither report nor extend it, as if it had too few instances. A larger pattern
	// that contains it is still found if it can be built another way.
	prune,
};

// A new pattern, as importance and filter see it.
//
// Its score is worked out when it is first looked at. A filter that prunes by the graph
// alone therefore also saves the time to score what it prunes. Copies share the score,
// and can be kept after the function returns.
class Candidate {
public:
	Candidate(std::shared_ptr<const Scorer> scorer, std::shared_ptr<const Graph> graph,
	          int size, InstanceListPtr instances,
	          std::optional<compression::Selection> selection = std::nullopt);

	const std::shared_ptr<const Graph>& graph() const;
	// Its number of edges, plus the labels beyond the first of each vertex and edge.
	int size() const;
	// Every instance in the data, overlapping ones included. In a collection, the
	// vertices of all graphs are numbered in one sequence, and so are the edges;
	// by_graph gives the numbers of each graph.
	const InstanceListPtr& all_instances() const;
	std::size_t num_instances() const {
		return all_instances()->size();
	}
	// How many graphs of a collection have an instance.
	std::size_t num_graphs() const;
	// Some of the instances in each graph, with that graph's own numbers.
	compression::InstanceLists
	by_graph(const std::vector<compression::Instance>& instances) const;

	// The disjoint instances that its score compresses the data by, and L(D | H).
	const compression::Selection& selection() const;
	const std::vector<compression::Instance>& instances() const {
		return selection().instances;
	}
	// Whether those are proven to be a best choice.
	bool optimal() const {
		return selection().optimal;
	}
	double pattern_length() const; // L(H), in bits
	double data_length() const {   // L(D | H), in bits
		return selection().length;
	}
	double uncompressed() const; // L(D), in bits
	// L(H) + L(D | H), in bits. Smaller is better.
	double mdl() const {
		return pattern_length() + data_length();
	}
	// L(D) minus mdl(). It is negative for a pattern that does not compress the data.
	double bits_saved() const {
		return uncompressed() - mdl();
	}

	// Whether the instances were chosen already.
	bool scored() const;
	// Whether both are the same candidate, or copies of it.
	bool same_as(const Candidate& other) const {
		return state_ == other.state_;
	}

private:
	struct State;
	std::shared_ptr<State> state_;
};

// What just happened in a search.
enum class Event {
	pattern,  // a new pattern was found
	extended, // every extension of a pattern of the size before was tried
	size,     // a size was finished, unless one pattern is extended at a time
};

// "pattern", "extended" or "size".
const char* event_name(Event event);

// How a search is going, as watch sees it.
class Status {
public:
	Event event;
	// The size being searched or, for Event::size, the one just finished.
	int size;
	// The new pattern, for Event::pattern; otherwise null. With two-stage selection,
	// its score can still improve when the size is finished.
	const MinedPattern* pattern;
	// How many patterns of this size were found so far, without pruned ones.
	std::size_t found;
	// How many patterns of the size before were extended so far, and how many there
	// are. In a search that extends one pattern at a time, how many of any size were
	// extended, and how many there are with those waiting for it.
	std::size_t extended;
	std::size_t to_extend;
	// The time since the search was started.
	double seconds;

	// The best patterns of the sizes that are finished, best first. In a search that
	// extends one pattern at a time, those found before the last step.
	std::vector<MinedPattern> best() const;
	// How many patterns and instances the finished sizes have.
	const std::vector<SizeCount>& sizes() const;
	// The result of the sizes that are finished.
	MiningResult result() const;
	// Ends the search once watch returns. What was found of an unfinished size is left
	// out of the result; a search that extends one pattern at a time keeps it.
	void stop(const std::string& reason = "the watch function stopped it") const;

private:
	friend class Miner;
	Status(Event event_, int size_, const MinedPattern* pattern_, std::size_t found_,
	       std::size_t extended_, std::size_t to_extend_, double seconds_, Miner& miner)
	    : event(event_), size(size_), pattern(pattern_), found(found_),
	      extended(extended_), to_extend(to_extend_), seconds(seconds_), miner_(miner) {
	}

	Miner& miner_;
};

// The functions that a search is given. Each can be left empty. An exception in one of
// them ends the search.
struct Hooks {
	// The patterns with the largest importance are the best ones, in place of those
	// that save the most bits. It must not return NaN.
	std::function<double(const Candidate&)> importance;
	// Called once with each new pattern that has enough instances.
	std::function<Verdict(const Candidate&)> filter;
	// Called after each new pattern, after each pattern that was extended and after
	// each size. It can stop the search.
	std::function<void(const Status&)> watch;
};

} // namespace itgm::mining

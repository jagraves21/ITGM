// itgm/mining/miner.hpp -- the search for the patterns that compress a graph best.
//
// Miner searches one pattern size at a time: Miner::step extends every pattern of the
// last size (breadth-first search), or the best ones (beam search), by one edge or
// label, in every way that occurs in the data, and scores the new patterns. mine() runs
// it to the end. In a depth-first, best-first or random search, a step extends one
// pattern instead of one size.
//
//     itgm::mining::Settings settings;
//     settings.max_size = 4;
//     const auto result = itgm::mining::mine(data, settings);
//     for (const auto& p : result.patterns) { ... }
//
// Given a folder, both keep the instances on the disk and save their results there (see
// saved.hpp), and resume() goes on with a search that was stopped.
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "itgm/graphs/dataset.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/mining/bound.hpp"
#include "itgm/mining/extend.hpp"
#include "itgm/mining/hooks.hpp"
#include "itgm/mining/initial.hpp"
#include "itgm/mining/joined.hpp"
#include "itgm/mining/result.hpp"
#include "itgm/mining/saved.hpp"
#include "itgm/mining/scoring.hpp"
#include "itgm/mining/settings.hpp"
#include "itgm/mining/state.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

class DiskStore;
class SpillingStore;

namespace detail {
class Shortlist;
}

// How many instances one size may have, in memory, when mine() chooses the largest
// size. In a search that extends one pattern at a time, how many all the patterns that
// are still to be extended may have together.
inline constexpr std::uint64_t max_instances = 1'000'000;

// A pattern in the running for the best ones, and the key of its smallest instance.
struct Ranked {
	MinedPattern pattern;
	std::vector<int> smallest;
};

// Where a search is after a finished size.
struct Checkpoint {
	double uncompressed = 0;
	std::vector<SizeCount> sizes;
	int next_id = 0;
	std::vector<Ranked> best; // best first
	std::vector<Known> last;  // the patterns of the last size to be extended, by ID
	// For the extension graph, if it is wanted.
	std::vector<MinedPattern> patterns;
	std::vector<Link> links;
};

// The most instances of the next size that come from one pattern of the last one, and
// the pattern's numbers of vertices and edges; those are 0 for the single edges and
// vertices, which come from no pattern. An initial pattern of the next size counts with
// its own numbers and all its instances.
struct NextCount {
	int num_vertices = 0;
	int num_edges = 0;
	std::uint64_t instances = 0;
};

// A search, one step at a time.
//
// The first step searches size 0, the single vertices, the next one size 1, the single
// edges and the vertices with two labels, and so on. The miner never decides how far to
// go, but a watch function can stop it: call step while finished is false, result at
// any time, and finish at the end. Settings::max_size is only written down for resume.
//
// In a depth-first, best-first or random search, the first step finds the single
// vertices and edges, or the initial patterns, and each other one extends one pattern,
// unless it has max_size. skip leaves the next pattern out. Settings::max_patterns is
// only written down.
//
// A miner is not for several threads at once. step and count_next throw MiningError
// when called while one of them runs, for example from one of the hooks.
class Miner {
public:
	// The data is a Graph, or a Dataset with one or with a collection, whose label
	// names go to a results folder. Throws MiningError for bad settings, and
	// GraphTypeError if the data does not fit the graph type. Without a store, instance
	// lists are kept in memory.
	explicit Miner(Dataset data, const Settings& settings = {}, Hooks hooks = {},
	               std::shared_ptr<Store> store = nullptr);
	// Goes on from a checkpoint of a search with the same data and settings, whose
	// store has the instance lists of the last size.
	Miner(Dataset data, const Settings& settings, Hooks hooks,
	      std::shared_ptr<Store> store, Checkpoint checkpoint);
	// Goes on from the state of a search that extends one pattern at a time, with the
	// same data and settings, whose store has the instance lists that it needs.
	Miner(Dataset data, const Settings& settings, Hooks hooks,
	      std::shared_ptr<Store> store, SearchState state);
	// Searches in a new results folder.
	Miner(Dataset data, const Settings& settings, Hooks hooks,
	      const std::filesystem::path& folder);

	Miner(const Miner&) = delete;
	Miner& operator=(const Miner&) = delete;

	// The data graph. The graphs of a collection are side by side in it.
	const Graph& data() const {
		return *data_;
	}
	// With the graph type, and whether there are functions, filled in.
	const Settings& settings() const {
		return settings_;
	}

	// The last size searched, or -1 before the first step. In a search that extends one
	// pattern at a time, the largest size that was looked for.
	int size() const {
		return static_cast<int>(at_.sizes.size()) - 1;
	}
	// Whether there is nothing left to extend.
	bool exhausted() const;
	// Why the watch function stopped the search, or "" if it did not.
	const std::string& stopped() const {
		return stopped_;
	}
	// Whether there is nothing left to extend, or the search was stopped.
	bool finished() const {
		return exhausted() || !stopped_.empty();
	}

	// Searches the next size. With a folder, what was found is safe on the disk when
	// this returns. If it throws, the result is still that of the sizes before, but the
	// search can only go on if its store kept their instance lists; a results folder
	// does, and a MemoryStore does not. If a watch function stops the search before the
	// size is finished, nothing of that size is kept.
	//
	// A depth-first, best-first or random search extends one pattern. If it is stopped
	// inside, it keeps what it found, and if this throws, the search cannot go on. A
	// results folder is only brought up to date every few minutes and by finish. After
	// a step that threw, the search can be resumed from what the folder has.
	void step();
	// Leaves out the pattern that a depth-first, best-first or random search would
	// extend next. The result is then never complete.
	void skip();

	// The most instances that the patterns of the next size can have together: the
	// number of ways to add one edge or label to an instance of the last size. It can
	// count an instance once for each step back from it. In a search that extends one
	// pattern at a time, the instances of the patterns that are still to be extended,
	// and the most that the next step can add.
	std::uint64_t count_next();
	// The same, one by one: for each pattern of the last size, or for those that wait
	// together and for the next one.
	std::vector<NextCount> next_counts();
	// Whether there is sure to be room for the instances of the next size: within the
	// disk limit, or without a folder, max_instances.
	bool next_fits();

	// What another miner needs to go on where this search is, which extends one pattern
	// at a time. Only for a store with saves_state.
	SearchState state() const;

	// The finished sizes. A search that extends one pattern at a time leaves best, last
	// and links empty, and patterns without their second scores; see best and
	// extension_graph.
	const Checkpoint& checkpoint() const {
		return at_;
	}
	const std::vector<SizeCount>& sizes() const {
		return at_.sizes;
	}
	// The best patterns so far, best first.
	std::vector<MinedPattern> best() const;
	// Every pattern so far and the steps between them, if the settings ask for it.
	ExtensionGraph extension_graph() const;
	// The same with everything else that is known. complete defaults to exhausted()
	// without a skipped pattern, and reason, which says why the search ended, to
	// stopped().
	MiningResult result(std::optional<bool> complete = std::nullopt,
	                    const std::string& reason = "") const;
	// Ends the search and returns its result. With a folder, a complete search leaves
	// only the files that were asked for, and cannot be resumed. Otherwise the folder
	// keeps what resume needs.
	MiningResult finish(std::optional<bool> complete = std::nullopt,
	                    const std::string& reason = "");

private:
	friend class Status;
	friend MiningResult resume(const std::filesystem::path& folder,
	                           std::optional<int> max_size,
	                           std::optional<std::uint64_t> max_disk, Hooks hooks,
	                           std::optional<int> max_patterns);
	friend MiningResult mine(Dataset data, const Settings& settings, Hooks hooks,
	                         const std::filesystem::path& folder);
	struct NewLevel;
	struct Built;
	struct Ordered;
	struct Prepared;
	class Busy;

	Miner(Prepared given, Hooks hooks, std::shared_ptr<Store> store);

	// Goes on with a stopped run.
	Miner(Run& run, const Settings& settings, Hooks hooks);
	MiningResult run();
	MiningResult search();
	MiningResult finish_complete();
	bool complete() const;
	// Leaves a folder that can be resumed.
	void stop_store(const std::string& reason);

	void stop(const std::string& reason);
	void report(Event event, int size, std::size_t found, std::size_t extended,
	            std::size_t to_extend, const MinedPattern* pattern = nullptr);
	void report_within(const NewLevel& level, Event event, int size,
	                   const MinedPattern* pattern = nullptr);
	void search_next();
	// Adds the initial patterns of a size before any others, unless built has them.
	void add_initial(NewLevel& level, int size, Built& built);
	void count_initial(int size, std::vector<NextCount>& out);
	void extend(NewLevel& level, int size, Built& built);
	void extend_one(NewLevel& level, int size, Known& known, Built& built);
	std::optional<int> add(NewLevel& level, int size,
	                       const std::shared_ptr<const Graph>& graph,
	                       const InstanceListPtr& instances,
	                       std::optional<std::vector<Permutation>> generators);
	std::optional<double> importance(const Candidate& candidate) const;
	std::vector<Ranked> rank(NewLevel& level);
	Ranked again(const Ranked& x) const;
	bool worthy(const Ranked& x) const;
	std::vector<bool> to_extend(const NewLevel& level) const;
	NextCount next_count(const Known& known) const;
	// For a branch and bound search. begin_bound finds the first threshold.
	void begin_bound();
	void lower_threshold(double score);

	// For the searches that extend one pattern at a time, in ordered.cpp.
	void go_on(SearchState state);
	Built& built_of(int size);
	detail::Shortlist& shortlist_of(int size);
	MiningResult search_ordered();
	void step_ordered();
	void find_first();
	void find_first(int size);
	void extend_next();
	void keep(NewLevel& level, int size, std::optional<int> parent = std::nullopt);
	void wait(NewLevel& level, int size, std::optional<int> parent);
	int take();
	void release(int id, int size);
	std::string extend_all();
	// For those with a results folder.
	bool spilled_fits(std::uint64_t numbers);
	void save_state(const std::optional<std::string>& reason = std::nullopt);
	void finish_spilling(const MiningResult& result);
	void stop_spilling(const std::string& reason, bool save);

	std::shared_ptr<const Joined> joined_;
	std::shared_ptr<const Graph> data_; // the joined graph
	Settings settings_;
	Hooks hooks_;
	Extender extender_;
	InitialPatterns initial_;
	std::shared_ptr<const Scorer> scorer_;
	std::shared_ptr<Store> store_;
	std::shared_ptr<DiskStore> disk_; // store_, if there is a folder, or the next one
	std::shared_ptr<SpillingStore> spilling_; // if one pattern is extended at a time
	Checkpoint at_;
	std::shared_ptr<Ordered> ordered_; // if one pattern is extended at a time
	std::unique_ptr<Bound> bound_;     // of a branch and bound search that has begun
	std::vector<double> found_scores_; // the best ones of its patterns, sorted
	std::string stopped_;
	std::atomic<bool> busy_{false};
	std::chrono::steady_clock::time_point started_ = std::chrono::steady_clock::now();
};

// The top_k patterns with the smallest L(H) + L(D | H).
//
// The data can be a collection of graphs. Every pattern is then scored on the whole
// collection (see compression/collection.hpp), and Settings::min_instances counts
// disjoint instances in all graphs together, so one in each of two graphs is enough for
// 2. All graphs must be labeled alike.
//
// Every connected pattern of size up to max_size with at least min_instances disjoint
// instances is scored on its own. Without a max_size, the search goes on while the next
// size is sure to fit: in memory, at most max_instances instances, and on the disk,
// within max_disk. The result says how far it got. Ties go to the smaller pattern, then
// to the one with the smallest instance. For the other ways to search, see
// Settings::search. With an importance function, the best patterns are those with the
// largest importance, whether or not they save bits. With two-stage selection, a filter
// sees the greedy score, and importance is asked again for the patterns that are scored
// again.
//
// folder is a new folder to search in. The disk then holds the instances of each size,
// the results are saved there (see saved.hpp), and resume can go on with a run that was
// stopped. Without one, everything stays in memory, and save_result can save the
// result.
//
// Throws MiningError for bad settings and if memory runs out, and DiskError if the disk
// is too small for a given max_size.
MiningResult mine(Dataset data, const Settings& settings = {}, Hooks hooks = {},
                  const std::filesystem::path& folder = {});

// Goes on with a search that was stopped, from the last size that it finished.
//
// The folder holds the data graph and the settings, so nothing else is needed. A new
// max_size or max_disk replaces the one given before. The result is the same as if the
// search had never stopped. Functions cannot be saved: if the search had an importance
// function or a filter, give the same one again. watch can be a new one, or left out.
//
// A search that extends one pattern at a time goes on from the last time that it was
// saved: where it ended, or if it was interrupted, a few minutes before. It takes a new
// max_patterns, but not another max_size.
MiningResult resume(const std::filesystem::path& folder,
                    std::optional<int> max_size = std::nullopt,
                    std::optional<std::uint64_t> max_disk = std::nullopt,
                    Hooks hooks = {}, std::optional<int> max_patterns = std::nullopt);

} // namespace itgm::mining

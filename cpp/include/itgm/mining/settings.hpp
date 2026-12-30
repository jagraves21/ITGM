// itgm/mining/settings.hpp -- the settings of a search.
#pragma once

#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/config.hpp"
#include "itgm/compression/scheme.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"
#include "itgm/mining/duplicates.hpp"
#include "itgm/mining/scoring.hpp"

namespace itgm::mining {

// Where the symmetries of a pattern come from.
enum class Automorphisms {
	// The search for its canonical form.
	canonical,
	// Lookups among its instances, which use no isomorphism test.
	lookup,
};

inline constexpr Automorphisms automorphism_sources[] = {Automorphisms::canonical,
                                                         Automorphisms::lookup};

// "canonical" or "lookup".
const char* automorphisms_name(Automorphisms automorphisms);
// Throws MiningError for an unknown name.
Automorphisms automorphisms_from_name(const std::string& name);

// Which instances of the patterns in the result are kept after the search. The chosen
// ones are always in MinedPattern::instances; all keeps every instance as well.
enum class SaveInstances { none, chosen, all };

inline constexpr SaveInstances save_instances_choices[] = {
    SaveInstances::none, SaveInstances::chosen, SaveInstances::all};

// "none", "chosen" or "all".
const char* save_instances_name(SaveInstances save_instances);
// Throws MiningError for an unknown name.
SaveInstances save_instances_from_name(const std::string& name);

// How to search.
enum class SearchBy {
	// Extend every pattern of a size to build the next one, so that none is missed.
	breadth_first,
	// Extend only the best beam_width patterns of each size.
	beam,
	// Extend one pattern at a time: the best of those that came from the last one.
	depth_first,
	// Extend one pattern at a time: the best that was found so far.
	best_first,
	// Extend one pattern at a time: the first one to extend on a random walk from a
	// single vertex or edge to larger and larger patterns.
	random,
	// Extend every pattern of a size, but leave out those that cannot lead to one of
	// the best (see bound.hpp). It finds the same best patterns as breadth_first.
	branch_and_bound,
};

// Those that the command-line tools offer: all but branch_and_bound.
inline constexpr SearchBy searches[] = {SearchBy::breadth_first, SearchBy::beam,
                                        SearchBy::depth_first, SearchBy::best_first,
                                        SearchBy::random};

// "breadth-first", "beam", "depth-first", "best-first", "random" or "branch-and-bound".
const char* search_name(SearchBy search);
// Throws MiningError for an unknown name.
SearchBy search_from_name(const std::string& name);

// The beam_width of a beam search that is not given one.
inline constexpr int default_beam_width = 50;

// Whether a search extends one pattern at a time.
inline constexpr bool one_at_a_time(SearchBy search) {
	return search == SearchBy::depth_first || search == SearchBy::best_first ||
	       search == SearchBy::random;
}

// The max_patterns of such a search that has neither that nor a max_size. Without a
// limit, it could go on forever.
inline constexpr int default_max_patterns = 10'000;

// The draws of a random search that is not given any, and the most it can have.
inline constexpr int default_draws = 8;
inline constexpr int max_draws = 1000;

// The rescore of a search with two-stage selection that is not given one. A beam search
// gets twice its beam_width if that is more: scoring no more patterns again than the
// beam extends cannot change which ones those are, because no score gets worse.
inline constexpr int default_rescore = 50;
// What that number was before it was a setting. It is only written down when it is
// another one, so a folder without it is from a search with this number.
inline constexpr int first_rescore = 10;

// What a search is asked for.
struct Settings {
	// How many patterns to return.
	int top_k = 10;
	// The largest pattern size to search. Without one, mine() goes on while the next
	// size is sure to fit: in memory, at most max_instances instances, and with a
	// results folder, within max_disk.
	std::optional<int> max_size;
	// The fewest disjoint instances a pattern may have. In a collection, those of all
	// graphs count together.
	int min_instances = 2;
	// How many graphs of a collection must have an instance. It has no influence on the
	// scores.
	int min_graphs = 1;
	// How to recognize a pattern reached before, and where symmetries come from.
	// Neither changes the result, except that the vertices of an instance of a
	// symmetric pattern can be listed in another order that fits as well.
	Duplicates duplicates = Duplicates::auto_;
	Automorphisms automorphisms = Automorphisms::canonical;
	// How to choose the instances behind a score. Only SelectBy::exact guarantees the
	// true best patterns; it throws CompressionError if a choice takes too many steps.
	SelectBy selection = SelectBy::two_stage;
	// How many patterns of each size two-stage selection scores again, or top_k if that
	// is larger. More take longer and can find better patterns, which the first stage
	// underrates. Only for that selection and not for a branch and bound search; a
	// Miner sets it to usual_rescore() if it is missing.
	std::optional<int> rescore;
	// How lengths are measured; see mdl_score. graph_type defaults to the data's
	// minimal type.
	compression::Mode mode = compression::Mode::lossless;
	std::optional<GraphType> graph_type;
	codes::CodeConfig config;
	bool theoretical = false;
	SaveInstances save_instances = SaveInstances::chosen;
	// Whether to keep every pattern searched and the steps between them.
	bool extension_graph = false;
	// The most bytes that a results folder may take up. By default 10 GB, or less if
	// half of the free space is less or if that would leave less than 5 GB free.
	std::optional<std::uint64_t> max_disk;
	// Whether to join the folder's files with every instance, one for each size, into
	// one.
	bool combine = false;
	// Whether the search has such a function; see Hooks. A Miner sets both.
	bool importance = false;
	bool filter = false;
	// Patterns to start from instead of every single vertex and edge. The search then
	// finds only patterns that contain one of them, with the same scores. Each must be
	// connected and fit the data, with the data's label numbers, and none may be larger
	// than max_size. All their instances are found first, however many there are. From
	// a pattern of one vertex, the search goes on to the edges at such vertices. A
	// results folder has them in a file of their own.
	std::vector<Graph> initial_patterns;
	// A beam search scores every pattern it builds, but extends only the best
	// beam_width of each size, as the same ranking as the final one orders them. It is
	// faster and can miss the best patterns; see MiningResult::exhaustive. Only a beam
	// search may have a beam_width, which a Miner sets to default_beam_width if it is
	// missing.
	//
	// A branch and bound search needs a max_size and the lossless mode, and cannot have
	// an extension_graph, an importance function, a filter or a results folder. Its
	// data is a single undirected graph without hyperedges, loops or parallel edges,
	// whose vertices and edges have at most one label each. Two-stage selection scores
	// all its patterns with auto. The sizes in the result only count the patterns that
	// it scored.
	SearchBy search = SearchBy::breadth_first;
	std::optional<int> beam_width;
	// A search that extends one pattern at a time reaches large patterns early, and
	// ends once it has found max_patterns. If it ends because nothing is left to
	// extend, it found what a breadth-first search finds. Without a max_size, it leaves
	// out a pattern if the instances in memory could then be more than max_instances.
	// It has no results folder. Only these searches may have max_patterns; with neither
	// that nor a max_size, a Miner sets it to default_max_patterns.
	std::optional<int> max_patterns;
	// At each step of its walks, a random search draws this many of the patterns one
	// step larger at random and goes to the best of them, so more draws are less
	// random. The same seed gives the same walks. Only a random search may have these,
	// which a Miner sets to default_draws and 0 if they are missing.
	std::optional<int> draws;
	std::optional<std::uint64_t> seed;

	// Whether some patterns are scored a second time, so that it has a rescore.
	bool has_second_stage() const;
	// The rescore that it gets if it is missing; see default_rescore.
	int usual_rescore() const;
	// Throws MiningError for a number that is too small, or for one that the way to
	// search does not have.
	void check() const;

	// The settings as text, with the names that a results folder gives them, in order.
	// graph_type must be set.
	std::vector<std::pair<std::string, std::string>> values() const;
	// The settings that values wrote, without the initial patterns. Throws FormatError
	// if one is missing or wrong.
	static Settings parse(const std::map<std::string, std::string>& values);
	// A number that tells runs apart: a checksum of the data graph and of the initial
	// patterns, as the text of .itgm files, and of the settings other than max_size,
	// max_patterns, max_disk and combine, which only say how far it gets and in how
	// many files. Its upper half is a CRC-32 and its lower half an Adler-32.
	std::uint64_t run_number(const std::string& data_text,
	                         const std::string& initial_text = "") const;
};

} // namespace itgm::mining

// itgm/mining/settings.hpp -- the settings of a search.
#pragma once

#include <optional>
#include <string>

#include "itgm/codes/config.hpp"
#include "itgm/compression/scheme.hpp"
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

// What a search is asked for.
struct Settings {
	// How many patterns to return.
	int top_k = 10;
	// The largest pattern size to search. Without one, mine() goes on while the next
	// size is sure to have at most max_instances instances.
	std::optional<int> max_size;
	// The fewest disjoint instances a pattern may have.
	int min_instances = 2;
	// How to recognize a pattern reached before, and where symmetries come from.
	// Neither changes the result, except that the vertices of an instance of a
	// symmetric pattern can be listed in another order that fits as well.
	Duplicates duplicates = Duplicates::auto_;
	Automorphisms automorphisms = Automorphisms::canonical;
	// How to choose the instances behind a score. Only SelectBy::exact guarantees the
	// true best patterns; it throws CompressionError if a choice takes too many steps.
	SelectBy selection = SelectBy::two_stage;
	// How lengths are measured; see mdl_score. graph_type defaults to the data's
	// minimal type.
	compression::Mode mode = compression::Mode::lossless;
	std::optional<GraphType> graph_type;
	codes::CodeConfig config;
	bool theoretical = false;
	SaveInstances save_instances = SaveInstances::chosen;
	// Whether to keep every pattern searched and the steps between them.
	bool extension_graph = false;

	// Throws MiningError for a number that is too small.
	void check() const;
};

} // namespace itgm::mining

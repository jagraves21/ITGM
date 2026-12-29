// itgm/mining/scoring.hpp -- scoring patterns, and the minimum number of disjoint
// instances.
//
// A pattern's score is L(H) + L(D | H), with the disjoint instances that
// compression::select_instances chooses. In a collection of graphs, it is the score
// that compression/collection.hpp defines.
#pragma once

#include <cstdint>
#include <memory>
#include <optional>
#include <string>

#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/scheme.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/mining/joined.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

// How to choose the instances that score a pattern: one method for all patterns, or
// two_stage, which uses greedy for every pattern and then auto for the best of each
// size.
enum class SelectBy { two_stage, greedy, swaps, exact, auto_ };

inline constexpr SelectBy selections[] = {SelectBy::two_stage, SelectBy::greedy,
                                          SelectBy::swaps, SelectBy::exact,
                                          SelectBy::auto_};

// "two-stage", "greedy", "swaps", "exact" or "auto".
const char* selection_name(SelectBy selection);
// Throws MiningError for an unknown name.
SelectBy selection_from_name(const std::string& name);

// How many patterns of each size two_stage scores again, unless the search returns more
// patterns than this.
inline constexpr std::size_t rescored = 10;

// The steps the exact search for a minimum of 3 or more disjoint instances may take
// before the pattern is kept without an answer.
inline constexpr std::uint64_t minimum_limit = 200'000;

// Scores the patterns of one data graph or of a collection, all in the same way.
//
// The instances in a collection have the numbers of the joined graph. The scores are
// those of compression::select_in_collection, but most of the work is only for the
// graphs that contain a pattern. The length of every graph with the ordinary code is
// worked out once. So is the length of every graph as a compressed one without
// instances: it only depends on the graph and on the alphabets of the compressed graph,
// which few patterns change.
class Scorer {
public:
	// graph_type defaults to the data's minimal type.
	explicit Scorer(std::shared_ptr<const Graph> data,
	                compression::Mode mode = compression::Mode::lossless,
	                const std::optional<GraphType>& graph_type = std::nullopt,
	                const codes::CodeConfig& config = {}, bool theoretical = false,
	                SelectBy selection = SelectBy::two_stage);
	explicit Scorer(std::shared_ptr<const Joined> data,
	                compression::Mode mode = compression::Mode::lossless,
	                const std::optional<GraphType>& graph_type = std::nullopt,
	                const codes::CodeConfig& config = {}, bool theoretical = false,
	                SelectBy selection = SelectBy::two_stage);

	bool two_stage() const {
		return selection_ == SelectBy::two_stage;
	}
	// L(D). A theoretical length can differ in its last digit when it is worked out
	// elsewhere, so a search that goes on keeps the one it had.
	double uncompressed() const {
		return uncompressed_;
	}
	void set_uncompressed(double length) {
		uncompressed_ = length;
	}
	// The graphs of a collection; null for a single graph.
	const Joined* collection() const;
	// How many graphs have one of the instances.
	std::size_t num_graphs(const InstanceList& instances) const;
	// L(H)
	double pattern_length(const Graph& pattern) const;
	// The instances to compress by, and L(D | H). method defaults to the one that every
	// pattern is scored with.
	compression::Selection
	select(const Graph& pattern, const InstanceList& instances,
	       std::optional<compression::Method> method = std::nullopt) const;
	// Whether minimum of the instances share no vertices. The answer is exact for a
	// minimum of 1 or 2. For more, it is true when the search takes more than limit
	// steps without settling it.
	bool has_disjoint(const Graph& pattern, const InstanceList& instances,
	                  std::size_t minimum, std::uint64_t limit = minimum_limit) const;

private:
	struct Collection;

	double length(const Graph& g) const;

	std::shared_ptr<const Graph> data_;
	compression::SelectOptions options_;
	SelectBy selection_;
	codes::GraphCode code_;
	double uncompressed_ = 0;
	std::shared_ptr<const Collection> collection_; // if there are several graphs
};

} // namespace itgm::mining

// itgm/mining/scoring.hpp -- scoring patterns, and the minimum number of disjoint
// instances.
//
// A pattern's score is L(H) + L(D | H), with the disjoint instances that
// compression::select_instances chooses.
#pragma once

#include <cstdint>
#include <memory>
#include <optional>
#include <string>

#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/scheme.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/graphs/graph.hpp"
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

// Scores the patterns of one data graph, all in the same way.
class Scorer {
public:
	// graph_type defaults to the data's minimal type.
	explicit Scorer(std::shared_ptr<const Graph> data,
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
	double length(const Graph& g) const;

	std::shared_ptr<const Graph> data_;
	compression::SelectOptions options_;
	SelectBy selection_;
	codes::GraphCode code_;
	double uncompressed_ = 0;
};

} // namespace itgm::mining

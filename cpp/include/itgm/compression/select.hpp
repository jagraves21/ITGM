// itgm/compression/select.hpp -- choosing which disjoint instances of a pattern to
// compress by.
//
// A pattern's instances in a graph often overlap, and compression needs disjoint
// ones. select_instances picks them, by default so that L(D | H) is as short as
// possible: an instance that costs more bits than it saves is left as it is. See
// "Choosing the Instances" in docs/theory/compression.md.
#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "itgm/compression/length.hpp"

namespace itgm::compression {

// The default limits of the exact and auto_ methods' exact search, in steps; the
// limit of auto_'s swaps, in steps of their own kind; and the steps that one set
// counts for in the modes where every set is measured.
inline constexpr std::uint64_t exact_limit = 20'000'000;
inline constexpr std::uint64_t auto_limit = 200'000;
inline constexpr std::uint64_t auto_swaps_limit = 5'000'000;
inline constexpr std::uint64_t steps_per_set = 1'000;

// How to search for the instances.
enum class Method {
	// Take the cheapest instance that overlaps none taken so far, again and again.
	greedy,
	// Start from greedy, then add, drop or exchange instances while that improves
	// the result.
	swaps,
	// A best set, or an error if the search takes too many steps.
	exact,
	// exact if it takes few steps, and otherwise what swaps finds in a limited number
	// of steps ("auto").
	auto_,
};

inline constexpr Method methods[] = {Method::greedy, Method::swaps, Method::exact,
                                     Method::auto_};

// "greedy", "swaps", "exact" or "auto".
const char* method_name(Method method);
// Throws CompressionError for an unknown name.
Method method_from_name(const std::string& name);

// What the best set is.
enum class Objective {
	// The shortest L(D | H); among equals, the most instances.
	length,
	// The most instances; among equals, the shortest L(D | H).
	size,
};

inline constexpr Objective objectives[] = {Objective::length, Objective::size};

// "length" or "size".
const char* objective_name(Objective objective);
// Throws CompressionError for an unknown name.
Objective objective_from_name(const std::string& name);

// Settings of select_instances.
struct SelectOptions : LengthOptions {
	// Whether to measure theoretical lengths.
	bool theoretical = false;
	Method method = Method::auto_;
	Objective objective = Objective::length;
	// The steps the exact search may take (methods exact and auto_). When it is
	// reached, exact throws and auto_ returns what its swaps found. Steps are
	// counted, not timed, so results are repeatable. The default is exact_limit or
	// auto_limit.
	std::optional<std::uint64_t> limit;
};

// The result of select_instances.
struct Selection {
	// The chosen instances, which are disjoint, sorted by their vertices.
	std::vector<Instance> instances;
	// L(D | H) when compressing by them, in bits: a whole number unless theoretical.
	double length = 0;
	// The method that found them (never auto_).
	Method method = Method::greedy;
	// Whether they are proven to be a best set for the objective.
	bool optimal = false;
};

// Chooses disjoint instances of pattern to compress data by. The instances given may
// overlap; those with the same vertices and edges count once, and the result does
// not depend on their order. Throws CompressionError for a bad pattern or instance,
// or if method exact reaches its limit.
//
// In the collapsing and lossless-ports modes instances affect each other's cost. The
// exact search then measures every disjoint set, which is practical for about 20
// instances, and the heuristics search with the lengths of non-collapsing and
// lossless and compare what they find by its real length.
Selection select_instances(const Graph& data, const Graph& pattern,
                           const std::vector<Instance>& instances,
                           const SelectOptions& options = {});

} // namespace itgm::compression

// itgad/near.hpp -- finding the near matches of a pattern.
//
// A near match lays a connected part of the norm over the data: some edges of the norm
// may be missing, with the vertices that lose their last edge, and labels may differ.
// Every edge that is left lies on a data edge of the same kind with exactly the images
// of its vertices.
//
// The search first takes away every set of at most max_changes edges that leaves the
// norm in one piece. It then lays what is left over the data one vertex at a time, next
// to those already laid, and gives up once more labels differ than are allowed. It
// follows the Python implementation step by step.
//
// One place in the data can be explained in several ways. The one with the fewest
// changes is kept, and of those one with the fewest missing edges. Where one near match
// lies within another, only the one with fewer changes is kept, or the larger one if
// they have as many.
#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

#include "itgm/graphs/graph.hpp"

namespace itgad {

// The default limit of near_matches and find_anomalies, in near matches.
inline constexpr std::uint64_t near_limit = 1'000'000;

struct NearMatch {
	// The data vertex and edge for each of the norm's, -1 for a missing one.
	std::vector<int> vertices;
	std::vector<int> edges;
	// Near matches are in the same group if what is there of the norm, with the labels
	// that are there, is isomorphic.
	int group = 0;
};

struct NearMatches {
	// How many sets of vertices have an exact instance of the norm.
	std::size_t num_instances = 0;
	// How many data vertices are in one.
	std::size_t num_covered = 0;
	// Sorted by vertices and edges. Groups are numbered as they come.
	std::vector<NearMatch> matches;
};

// The near matches of norm with at most max_changes missing edges and changed labels,
// one for each place. Unless overlap, they share no vertex with an exact instance.
//
// Throws AnomalyError if the norm has no edge or is not connected, if max_changes < 1,
// or if there are more than limit near matches (nullopt for no limit); and
// itgm::CompressionError if the norm does not fit the data or has more than limit
// instances.
NearMatches near_matches(const itgm::Graph& data, const itgm::Graph& norm,
                         int max_changes = 1, bool overlap = false,
                         std::optional<std::uint64_t> limit = near_limit);

} // namespace itgad

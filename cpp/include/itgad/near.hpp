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

#include "itgm/compression/instances.hpp"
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

// Checks that a graph can be the norm of the data. Throws AnomalyError if it has no
// edge or is not connected, or if max_changes < 1, and itgm::CompressionError if it
// does not fit the data.
void check_norm(const itgm::Graph& data, const itgm::Graph& norm, int max_changes = 1);

// How much of the data the exact instances of the norm cover.
struct Coverage {
	// How many sets of vertices have an instance.
	std::size_t places = 0;
	// The data vertices that are in one, sorted.
	std::vector<int> vertices;
};
Coverage coverage_of(const std::vector<itgm::compression::Instance>& instances);

// The near matches of norm with at most max_changes missing edges and changed labels,
// one for each place, sorted by vertices and edges. Groups are numbered as they come.
// instances has every exact instance, as itgm::compression::find_instances finds them.
// Unless overlap, the near matches share no vertex with one.
//
// Throws as check_norm does, and AnomalyError if there are more than limit near matches
// (nullopt for no limit).
std::vector<NearMatch>
near_matches(const itgm::Graph& data, const itgm::Graph& norm,
             const std::vector<itgm::compression::Instance>& instances,
             int max_changes = 1, bool overlap = false,
             std::optional<std::uint64_t> limit = near_limit);

} // namespace itgad

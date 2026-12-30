// itgad/anomalies.hpp -- ITGAD, Information-Theoretic Graph Anomaly Detection: where a
// graph almost follows its best pattern.
//
// The method is GBAD, graph-based anomaly detection, by William Eberle and Lawrence
// Holder:
//
//   W. Eberle and L. Holder. Anomaly detection in data represented as graphs.
//   Intelligent Data Analysis 11(6), 2007.
//
// This is an independent implementation, not their software, which is called gbad. What
// it adds to the method is marked as an addition where it is described: costs that can
// be set for each kind of change, the score in bits (ChangeCode and ExtraCode), and
// graphs of every type that itgm has.
//
// It takes two steps. itgm::mining::mine finds the pattern that compresses the data
// best, the norm, and find_anomalies finds the places that differ from it a little, and
// the extra parts at the places that do not.
#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

#include "itgm/graphs/dataset.hpp"
#include "itgm/graphs/graph.hpp"

#include "itgad/changes.hpp"
#include "itgad/near.hpp"

namespace itgad {

// What the frequency of an anomaly is multiplied by: the cost of its changes, as in
// GBAD, or the bits it takes to describe them, an addition of ITGAD.
enum class Score { cost, bits };

// A place in the data that almost matches the norm, or an extra edge at one that does.
struct Anomaly {
	// The data vertex and edge for each of the norm's, -1 for a missing one.
	std::vector<int> vertices;
	std::vector<int> edges;
	// How it differs from the norm.
	std::vector<Change> changes;
	// How many of the places found look like this one, itself included. For an extra
	// edge, how many of the extra edges do.
	std::size_t frequency = 0;
	double cost = 0;
	double bits = 0;
	// The lowest is the most anomalous. It is the frequency times the cost or the bits,
	// or for an extra edge and its cost, the share times the average cost of its
	// changes.
	double score = 0;
	// The extra data edge, if there is one. Then vertices and edges are the instance
	// that it is attached to.
	std::optional<int> extra_edge = std::nullopt;
	// For an extra edge, the frequency divided by the number of extra edges.
	double share = 0;
	// Which graph of a collection it is in. The vertices and edges have that graph's
	// own numbers.
	std::size_t graph = 0;

	// "changed" if only labels differ, "missing" if parts are only missing, "mixed" if
	// both, and "extra" for an extra edge.
	const char* kind() const;
};

struct Findings {
	// How many sets of vertices have an exact instance of the norm.
	std::size_t num_instances = 0;
	// How many data vertices are in one. If it is few, the norm says little about what
	// is normal in the data.
	std::size_t num_covered = 0;
	// How many graphs of a collection have an instance.
	std::size_t num_graphs = 0;
	// The changed and missing parts, the most anomalous first.
	std::vector<Anomaly> anomalies;
	// The extra edges, the most anomalous first. They are a list of their own because a
	// share cannot be compared with a cost.
	std::vector<Anomaly> extras;

	// All anomalies in one list, by their bits times their frequency, whichever score
	// they were found with.
	std::vector<Anomaly> by_bits() const;
};

struct Options {
	// The most changes a place may have: a missing edge, or a label that is another
	// one. A vertex that has lost its last edge is missing too, which does not count
	// here, but does for the cost.
	int max_changes = 1;
	// These change the scores, but not which places are found.
	Costs costs = {};
	Score score = Score::cost;
	// Whether to keep the places that share a vertex with an exact instance of the
	// norm. They are usually a part of the instance and a random neighbor. In the same
	// way, an edge that is in an instance is not extra to another one unless this is
	// set.
	bool overlap = false;
	// Whether bits are left as they are and not rounded up to whole ones.
	bool theoretical = false;
	std::optional<std::uint64_t> limit = near_limit;
	// The kinds to look for: GBAD's modifications, deletions and insertions. Places
	// that are both changed and missing need both.
	bool changed = true;
	bool missing = true;
	bool extra = true;
};

// The places in data that differ from the norm a little, and the extra edges at the
// places that do not. Throws as near_matches does, AnomalyError for a bad cost, and
// itgm::CompressionError if the norm has more than limit instances.
//
// The data is one graph or a collection. In a collection, the frequencies count all
// graphs together.
Findings find_anomalies(const itgm::Dataset& data, const itgm::Graph& norm,
                        const Options& options = {});

} // namespace itgad

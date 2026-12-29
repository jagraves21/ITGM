// itgm/mining/joined.hpp -- a collection of graphs as one graph.
//
// A search grows its patterns in one graph. For a collection, that is the joined graph:
// all graphs side by side, their vertices numbered in one sequence, and their edges
// too. Patterns are connected, so every instance lies inside one of the graphs, and the
// instances of the joined graph are those of all the graphs. Only the scores need to
// know which graph is which (see scoring.hpp).
#pragma once

#include <cstddef>
#include <memory>
#include <utility>
#include <vector>

#include "itgm/compression/collection.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/graphs/dataset.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

// The graphs of a dataset, side by side as one. A single graph is that graph.
class Joined {
public:
	explicit Joined(std::shared_ptr<const Dataset> data);

	const std::shared_ptr<const Dataset>& dataset() const {
		return dataset_;
	}
	const std::shared_ptr<const Graph>& graph() const {
		return graph_;
	}
	// How many graphs there are.
	std::size_t size() const {
		return dataset_->size();
	}
	// The number of the first vertex of each graph, and after them, the number of
	// vertices of all graphs. The same for the edges.
	const std::vector<int>& vertex_starts() const {
		return vertex_starts_;
	}
	const std::vector<int>& edge_starts() const {
		return edge_starts_;
	}

	// How many graphs have one of the instances of a pattern.
	std::size_t num_graphs(const InstanceList& instances) const;
	// Each graph that has any, with its instances, which have that graph's own numbers.
	std::vector<std::pair<std::size_t, std::vector<compression::Instance>>>
	lists(const InstanceList& instances) const;
	// The instances in each graph, with that graph's own numbers.
	compression::InstanceLists
	split(const std::vector<compression::Instance>& instances) const;
	// An instance in graph i, with the numbers of the joined graph.
	compression::Instance join(std::size_t i, compression::Instance instance) const;

private:
	// The graph that a vertex of the joined graph is in.
	std::size_t graph_of(int vertex) const;
	// Calls run(graph, start, stop) for each graph with instances: which part of the
	// list they are. The instances are sorted by their keys, so those of a graph are
	// next to each other, and the graphs in order.
	template <typename Run>
	void each_run(const InstanceList& instances, Run&& run) const;

	std::shared_ptr<const Dataset> dataset_;
	std::vector<int> vertex_starts_;
	std::vector<int> edge_starts_;
	std::shared_ptr<const Graph> graph_;
};

} // namespace itgm::mining

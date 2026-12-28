// itgm/mining/initial.hpp -- the patterns that a search starts from, if it is given
// any.
//
// A search usually starts from every single vertex and edge. With initial patterns, it
// starts from those instead and finds only patterns that contain one of them. Every
// instance of an initial pattern is found first, because an Extender needs complete
// instance lists.
//
// An initial pattern can be of any size. A search of one size after another adds it
// when it comes to that size, before it extends the patterns that are one smaller.
#pragma once

#include <map>
#include <memory>
#include <optional>
#include <vector>

#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/graph_type.hpp"
#include "itgm/mining/extend.hpp"

namespace itgm::mining {

// The number of edges, plus the labels beyond the first of each vertex and edge.
int pattern_size(const Graph& pattern);

// Whether the edges of a graph join all its vertices.
bool is_connected(const Graph& graph);

// The initial patterns viewed as graphs of type t, like the data. Throws MiningError if
// one does not fit the data, or is larger than max_size.
std::vector<Graph> fit_initial(const std::vector<Graph>& patterns, const Graph& data,
                               const GraphType& t, std::optional<int> max_size);

// The initial patterns of a search, with their instances.
class InitialPatterns {
public:
	explicit InitialPatterns(const std::vector<Graph>& patterns);

	bool empty() const {
		return by_size_.empty();
	}
	// The largest size, or -1 if there are no initial patterns.
	int largest() const;
	// The initial patterns of one size with all their instances, in the order they were
	// given. Those that occur nowhere or came before are left out. They are kept until
	// forget.
	const std::vector<Found>& of_size(const Extender& extender, int size);
	// Lets go of the instances of a size.
	void forget(int size);

private:
	std::map<int, std::vector<std::shared_ptr<const Graph>>> by_size_;
	std::map<int, std::vector<Found>> found_;
};

} // namespace itgm::mining

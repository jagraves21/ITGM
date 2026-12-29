#include "itgm/mining/joined.hpp"

#include <algorithm>

namespace itgm::mining {

using compression::Instance;

namespace {

void shift(Instance& instance, int v, int e) {
	for (int& x : instance.vertices) {
		x += v;
	}
	for (int& x : instance.edges) {
		x += e;
	}
}

std::vector<int> shifted(const IntSet& vertices, int v) {
	std::vector<int> out(vertices.begin(), vertices.end());
	for (int& x : out) {
		x += v;
	}
	return out;
}

Graph join_graphs(const Dataset& data, const std::vector<int>& starts) {
	std::vector<Edge> edges;
	std::vector<IntSet> labels;
	for (std::size_t i = 0; i < data.size(); ++i) {
		const Graph& g = data[i];
		for (const Edge& e : g.edges()) {
			const std::vector<int> own(e.labels().begin(), e.labels().end());
			edges.push_back(
			    e.is_directed()
			        ? Edge::directed(shifted(e.tail(), starts[i]),
					                 shifted(e.head(), starts[i]), own)
					: Edge::undirected(shifted(e.vertices(), starts[i]), own));
		}
		labels.insert(labels.end(), g.vertex_labels().begin(), g.vertex_labels().end());
	}
	return Graph(starts.back(), std::move(edges), std::move(labels), data.alphabets());
}

} // namespace

Joined::Joined(std::shared_ptr<const Dataset> data)
    : dataset_(std::move(data)), vertex_starts_{0}, edge_starts_{0} {
	for (const Graph& g : *dataset_) {
		vertex_starts_.push_back(vertex_starts_.back() + g.num_vertices());
		edge_starts_.push_back(edge_starts_.back() + static_cast<int>(g.num_edges()));
	}
	graph_ =
	    size() == 1
	        ? std::shared_ptr<const Graph>(dataset_, &(*dataset_)[0])
	        : std::make_shared<const Graph>(join_graphs(*dataset_, vertex_starts_));
}

std::size_t Joined::graph_of(int vertex) const {
	const auto after =
	    std::upper_bound(vertex_starts_.begin(), vertex_starts_.end(), vertex);
	return static_cast<std::size_t>(after - vertex_starts_.begin()) - 1;
}

template <typename Run>
void Joined::each_run(const InstanceList& instances, Run&& run) const {
	std::size_t start = 0;
	while (start < instances.size()) {
		const std::size_t i = graph_of(instances.vertices(start)[0]);
		const int end = vertex_starts_[i + 1];
		// Binary search for the first instance in another graph.
		std::size_t low = start + 1;
		std::size_t high = instances.size();
		while (low < high) {
			const std::size_t middle = low + (high - low) / 2;
			if (instances.vertices(middle)[0] >= end) {
				high = middle;
			} else {
				low = middle + 1;
			}
		}
		run(i, start, low);
		start = low;
	}
}

std::size_t Joined::num_graphs(const InstanceList& instances) const {
	if (size() == 1) {
		return instances.size() != 0 ? 1 : 0;
	}
	std::size_t count = 0;
	each_run(instances, [&](std::size_t, std::size_t, std::size_t) { ++count; });
	return count;
}

std::vector<std::pair<std::size_t, std::vector<Instance>>>
Joined::lists(const InstanceList& instances) const {
	std::vector<std::pair<std::size_t, std::vector<Instance>>> out;
	each_run(instances, [&](std::size_t i, std::size_t start, std::size_t stop) {
		std::vector<Instance> found;
		found.reserve(stop - start);
		for (std::size_t k = start; k < stop; ++k) {
			found.push_back(instances[k]);
			shift(found.back(), -vertex_starts_[i], -edge_starts_[i]);
		}
		out.emplace_back(i, std::move(found));
	});
	return out;
}

compression::InstanceLists Joined::split(const std::vector<Instance>& instances) const {
	compression::InstanceLists out(size());
	for (const Instance& x : instances) {
		const std::size_t i = graph_of(x.vertices.at(0));
		out[i].push_back(x);
		shift(out[i].back(), -vertex_starts_[i], -edge_starts_[i]);
	}
	return out;
}

Instance Joined::join(std::size_t i, Instance instance) const {
	shift(instance, vertex_starts_[i], edge_starts_[i]);
	return instance;
}

} // namespace itgm::mining

#include "itgm/mining/initial.hpp"

#include <algorithm>
#include <memory>
#include <set>
#include <string>
#include <utility>

#include "itgm/compression/find.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/errors.hpp"
#include "itgm/graphs/dataset.hpp"

namespace itgm::mining {

namespace {

// Every instance of a pattern, as Extension::collect lists them.
InstanceListPtr instances_of(const Extender& extender, const Graph& pattern) {
	const KeyMaker keyed(extender, pattern);
	std::map<Key, compression::Instance> rows;
	Key key;
	// In multi-labeled data, an instance can come in several ways.
	for (auto& x :
	     compression::find_instances(extender.data(), pattern, std::nullopt)) {
		keyed(x.vertices.data(), x.edges.data(), key);
		rows.emplace(key, std::move(x));
	}
	std::vector<int> numbers;
	for (const auto& [name, x] : rows) {
		numbers.insert(numbers.end(), x.vertices.begin(), x.vertices.end());
		numbers.insert(numbers.end(), x.edges.begin(), x.edges.end());
	}
	return std::make_shared<InstanceList>(pattern.num_vertices(),
	                                      static_cast<int>(pattern.num_edges()),
	                                      std::move(numbers));
}

} // namespace

int pattern_size(const Graph& pattern) {
	std::size_t size = pattern.num_edges();
	for (const IntSet& labels : pattern.vertex_labels()) {
		size += std::max<std::size_t>(labels.size(), 1) - 1;
	}
	for (const Edge& e : pattern.edges()) {
		size += std::max<std::size_t>(e.labels().size(), 1) - 1;
	}
	return static_cast<int>(size);
}

bool is_connected(const Graph& graph) {
	std::vector<char> reached(static_cast<std::size_t>(graph.num_vertices()), 0);
	std::vector<char> seen(graph.num_edges(), 0);
	std::vector<int> left{0};
	reached[0] = 1;
	while (!left.empty()) {
		const int v = left.back();
		left.pop_back();
		for (int e : graph.incident_edges(v)) {
			const auto i = static_cast<std::size_t>(e);
			if (seen[i]) {
				continue;
			}
			seen[i] = 1;
			for (int w : graph.edges()[i].all_vertices()) {
				if (!reached[static_cast<std::size_t>(w)]) {
					reached[static_cast<std::size_t>(w)] = 1;
					left.push_back(w);
				}
			}
		}
	}
	return std::find(reached.begin(), reached.end(), 0) == reached.end();
}

std::vector<Graph> fit_initial(const std::vector<Graph>& patterns, const Graph& data,
                               const GraphType& t, std::optional<int> max_size) {
	std::vector<Graph> out;
	if (patterns.empty()) {
		return out;
	}
	const Alphabets alphabets = data.as_type(t).alphabets();
	int largest = 0;
	for (std::size_t i = 0; i < patterns.size(); ++i) {
		const std::string which = patterns.size() > 1
		                              ? "initial pattern " + std::to_string(i)
		                              : "the initial pattern";
		if (!is_connected(patterns[i])) {
			throw MiningError(which + " must be connected");
		}
		try {
			const Graph matched = match_labels(patterns[i], data.alphabets(), {})[0];
			compression::check_pattern(matched, data, data.minimal_type());
			const Graph viewed = matched.as_type(t);
			out.emplace_back(viewed.num_vertices(), viewed.edges(),
			                 viewed.vertex_labels(), alphabets);
		} catch (const Error& e) {
			throw MiningError(which + " does not fit the data: " + e.what());
		}
		largest = std::max(largest, pattern_size(out.back()));
	}
	if (max_size && largest > *max_size) {
		throw MiningError("an initial pattern has size " + std::to_string(largest) +
		                  ", so max_size must be at least that, got " +
		                  std::to_string(*max_size));
	}
	return out;
}

InitialPatterns::InitialPatterns(const std::vector<Graph>& patterns) {
	for (const Graph& pattern : patterns) {
		by_size_[pattern_size(pattern)].push_back(
		    std::make_shared<const Graph>(pattern));
	}
}

int InitialPatterns::largest() const {
	return by_size_.empty() ? -1 : by_size_.rbegin()->first;
}

const std::vector<Found>& InitialPatterns::of_size(const Extender& extender, int size) {
	const auto known = found_.find(size);
	if (known != found_.end()) {
		return known->second;
	}
	std::vector<Found> found;
	std::set<Key> keys;
	const auto patterns = by_size_.find(size);
	if (patterns != by_size_.end()) {
		for (const auto& pattern : patterns->second) {
			InstanceListPtr instances = instances_of(extender, *pattern);
			if (instances->size() != 0 &&
			    keys.insert(extender.key(*pattern, instances->vertices(0),
			                             instances->edges(0)))
			        .second) {
				found.push_back({pattern, std::move(instances)});
			}
		}
	}
	return found_.emplace(size, std::move(found)).first->second;
}

void InitialPatterns::forget(int size) {
	found_.erase(size);
}

} // namespace itgm::mining

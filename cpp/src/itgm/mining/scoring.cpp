#include "itgm/mining/scoring.hpp"

#include <algorithm>
#include <map>
#include <mutex>
#include <numeric>
#include <tuple>
#include <unordered_map>

#include "itgm/compression/detail/collection.hpp"
#include "itgm/compression/header.hpp"
#include "itgm/compression/length.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"

namespace itgm::mining {

using compression::Method;

namespace {

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

Method method_of(SelectBy selection) {
	switch (selection) {
	case SelectBy::two_stage:
	case SelectBy::greedy:
		return Method::greedy;
	case SelectBy::swaps:
		return Method::swaps;
	case SelectBy::exact:
		return Method::exact;
	case SelectBy::auto_:
		return Method::auto_;
	}
	return Method::greedy;
}

using Sets = std::vector<std::vector<int>>;

// The vertex sets of the instances, each once.
Sets vertex_sets(const InstanceList& instances) {
	Sets out;
	out.reserve(instances.size());
	for (std::size_t i = 0; i < instances.size(); ++i) {
		auto& x = out.emplace_back(instances.vertices(i), instances.edges(i));
		std::sort(x.begin(), x.end());
	}
	std::sort(out.begin(), out.end());
	out.erase(std::unique(out.begin(), out.end()), out.end());
	return out;
}

// Whether two of the sets are disjoint.
bool two_disjoint(const Sets& sets) {
	const std::size_t total = sets.size();
	std::unordered_map<int, std::vector<std::size_t>> members;
	for (std::size_t i = 0; i < total; ++i) {
		for (int v : sets[i]) {
			members[v].push_back(i);
		}
	}
	// The sets that meet x number at most the sum over its vertices, so usually the
	// first x tried has a partner. Bit sets settle the rest.
	std::vector<std::size_t> most(total, 0);
	for (const auto& item : members) {
		if (item.second.size() == total) {
			return false; // all of them share a vertex
		}
		for (std::size_t i : item.second) {
			most[i] += item.second.size();
		}
	}
	if (*std::min_element(most.begin(), most.end()) < total) {
		return true;
	}
	std::vector<std::size_t> order(total);
	std::iota(order.begin(), order.end(), std::size_t{0});
	std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
		return std::tie(most[a], a) < std::tie(most[b], b);
	});
	using Bits = std::vector<std::uint64_t>;
	std::unordered_map<int, Bits> masks;
	for (const auto& [v, list] : members) {
		Bits& bits = masks[v];
		bits.assign(total / 64 + 1, 0);
		for (std::size_t i : list) {
			bits[i / 64] |= std::uint64_t{1} << (i % 64);
		}
	}
	for (std::size_t i : order) {
		itgm::detail::poll_interrupt();
		std::vector<const Bits*> mine;
		for (int v : sets[i]) {
			mine.push_back(&masks.at(v));
		}
		for (std::size_t w = 0; w * 64 < total; ++w) {
			std::uint64_t met = 0;
			for (const Bits* bits : mine) {
				met |= (*bits)[w];
			}
			const std::size_t left = total - w * 64;
			const std::uint64_t every =
			    left >= 64 ? ~std::uint64_t{0} : (std::uint64_t{1} << left) - 1;
			if (met != every) {
				return true;
			}
		}
	}
	return false;
}

// Whether taking every set that is disjoint from those taken gives enough. The vertices
// are less than n.
bool many_disjoint(const Sets& sets, std::size_t minimum, int n) {
	std::vector<char> used(at(n), 0);
	std::size_t taken = 0;
	for (const auto& x : sets) {
		if (std::none_of(x.begin(), x.end(), [&](int v) { return used[at(v)] != 0; })) {
			for (int v : x) {
				used[at(v)] = 1;
			}
			if (++taken == minimum) {
				return true;
			}
		}
	}
	return false;
}

} // namespace

const char* selection_name(SelectBy selection) {
	return selection == SelectBy::two_stage
	           ? "two-stage"
			   : compression::method_name(method_of(selection));
}

SelectBy selection_from_name(const std::string& name) {
	std::string names;
	for (SelectBy s : selections) {
		if (name == selection_name(s)) {
			return s;
		}
		names += (names.empty() ? "" : ", ") + detail::py_repr(selection_name(s));
	}
	throw MiningError("unknown selection " + detail::py_repr(name) +
	                  "; expected one of " + names);
}

Scorer::Scorer(std::shared_ptr<const Graph> data, compression::Mode mode,
               const std::optional<GraphType>& graph_type,
               const codes::CodeConfig& config, bool theoretical, SelectBy selection)
    : data_(std::move(data)), selection_(selection),
      code_(graph_type.value_or(data_->minimal_type()), data_->alphabets(), config) {
	options_.mode = mode;
	options_.graph_type = code_.graph_type();
	options_.config = config;
	options_.theoretical = theoretical;
	options_.check = false;
	options_.method = method_of(selection);
	uncompressed_ = length(*data_);
}

// What a Scorer knows about a collection.
struct Scorer::Collection {
	std::shared_ptr<const Joined> joined;
	bool theoretical;
	compression::LengthOptions options; // with the type that the graphs are coded with
	double header = 0;
	std::vector<double> plain; // the length of each graph with the ordinary code
	double sum = 0;            // of those
	std::vector<double> lists; // the bits of the list of compressed graphs, by number
	std::vector<GraphType> contents; // the content types of the graphs, each once

	// The bits saved in each graph by compressing it without an instance, which are
	// usually negative, and the largest.
	struct Empty {
		std::vector<double> saved;
		double most = 0;
	};
	mutable std::mutex mutex; // guards empty
	// By the sizes of the compressed graphs' alphabets.
	mutable std::map<std::vector<int>, std::shared_ptr<const Empty>> empty;

	Collection(std::shared_ptr<const Joined> data,
	           const compression::SelectOptions& given, const GraphType& declared)
	    : joined(std::move(data)), theoretical(given.theoretical), options(given) {
		const Dataset& graphs = *joined->dataset();
		GraphType used = declared;
		if (compression::is_lossless(options.mode)) {
			used = compression::used_type(graphs, declared);
			header =
			    compression::detail::collection_header_length(declared, theoretical);
		}
		options.graph_type = used;
		const codes::GraphCode code(used, graphs.alphabets(), options.config);
		for (const Graph& g : graphs) {
			plain.push_back(theoretical ? code.theoretical_length(g)
			                            : static_cast<double>(code.length(g)));
			const GraphType content = compression::content_type(g, used);
			if (std::find(contents.begin(), contents.end(), content) ==
			    contents.end()) {
				contents.push_back(content);
			}
		}
		sum = std::accumulate(plain.begin(), plain.end(), 0.0);
		lists = compression::detail::list_lengths(graphs.size(), theoretical);
	}

	std::shared_ptr<const Empty> without_instances(const Graph& pattern) const {
		const Dataset& graphs = *joined->dataset();
		std::vector<int> key;
		for (const GraphType& content : contents) {
			const Alphabets a =
			    compression::Scheme(pattern, *options.graph_type, graphs.alphabets(),
				                    options.mode, content)
			        .compressed_alphabets;
			key.insert(key.end(), {a.vertex(), a.undirected(), a.directed()});
		}
		const std::lock_guard<std::mutex> lock(mutex);
		auto& found = empty[key];
		if (!found) {
			auto made = std::make_shared<Empty>();
			for (std::size_t i = 0; i < graphs.size(); ++i) {
				const double length =
				    theoretical ? compression::theoretical_compressed_length(
				                      graphs[i], pattern, {}, options)
					            : static_cast<double>(compression::compressed_length(
				                      graphs[i], pattern, {}, options));
				made->saved.push_back(plain[i] - length);
			}
			made->most = *std::max_element(made->saved.begin(), made->saved.end());
			found = std::move(made);
		}
		return found;
	}

	// Whether listing graphs without an instance could pay off when support graphs have
	// one, and most is the most that it saves in one graph.
	//
	// The list is longest when half of the graphs are on it, and as long for m graphs
	// as for all but m. So with few graphs on it, it only gets shorter by listing most
	// of the others, which costs bits for each.
	bool needs_empty(std::size_t support, double most) const {
		const std::size_t n = plain.size();
		if (2 * support >= n || most >= 0) {
			return true;
		}
		const auto others = static_cast<double>(n - 2 * support + 1);
		return others * -most <= lists[support] - lists[0] + 1e-3;
	}

	compression::Selection select(const Graph& pattern, const InstanceList& instances,
	                              compression::SelectOptions how) const {
		how.graph_type = options.graph_type;
		const Dataset& graphs = *joined->dataset();
		std::vector<compression::detail::Listable> candidates;
		std::vector<std::vector<compression::Instance>> chosen(graphs.size());
		std::vector<double> saved(graphs.size(), 0);
		std::vector<char> has(graphs.size(), 0);
		compression::Selection out;
		out.method = Method::exact;
		for (const auto& [i, found] : joined->lists(instances)) {
			itgm::detail::poll_interrupt();
			auto s = compression::select_instances(graphs[i], pattern, found, how);
			if (s.method == Method::greedy ||
			    (s.method == Method::swaps && out.method == Method::exact)) {
				out.method = s.method;
			}
			has[i] = 1;
			saved[i] = plain[i] - s.length;
			chosen[i] = std::move(s.instances);
			candidates.push_back(
			    {static_cast<int>(i), saved[i], chosen[i].size(), false});
		}
		const auto rest = without_instances(pattern);
		if (needs_empty(candidates.size(), rest->most)) {
			for (std::size_t i = 0; i < graphs.size(); ++i) {
				if (!has[i]) {
					saved[i] = rest->saved[i];
					candidates.push_back({static_cast<int>(i), saved[i], 0, false});
				}
			}
		}
		const auto listed = compression::detail::choose_graphs(sum, lists, candidates);
		double less = 0;
		for (int graph : listed) {
			const std::size_t i = at(graph);
			less += saved[i];
			for (compression::Instance& x : chosen[i]) {
				out.instances.push_back(joined->join(i, std::move(x)));
			}
		}
		out.length = header + lists[listed.size()] + sum - less;
		out.optimal = out.method == Method::exact;
		return out;
	}
};

Scorer::Scorer(std::shared_ptr<const Joined> data, compression::Mode mode,
               const std::optional<GraphType>& graph_type,
               const codes::CodeConfig& config, bool theoretical, SelectBy selection)
    : Scorer(data->graph(), mode, graph_type.value_or(data->dataset()->minimal_type()),
	         config, theoretical, selection) {
	if (data->size() > 1) {
		auto made = std::make_shared<const Collection>(std::move(data), options_,
		                                               code_.graph_type());
		uncompressed_ = made->sum + made->header;
		collection_ = std::move(made);
	}
}

const Joined* Scorer::collection() const {
	return collection_ ? collection_->joined.get() : nullptr;
}

std::size_t Scorer::num_graphs(const InstanceList& instances) const {
	if (!collection_) {
		return instances.size() != 0 ? 1 : 0;
	}
	return collection_->joined->num_graphs(instances);
}

double Scorer::length(const Graph& g) const {
	return options_.theoretical ? code_.theoretical_length(g)
	                            : static_cast<double>(code_.length(g));
}

double Scorer::pattern_length(const Graph& pattern) const {
	return length(pattern);
}

compression::Selection Scorer::select(const Graph& pattern,
                                      const InstanceList& instances,
                                      std::optional<Method> method) const {
	compression::SelectOptions options = options_;
	options.method = method.value_or(options_.method);
	if (collection_) {
		return collection_->select(pattern, instances, options);
	}
	return compression::select_instances(*data_, pattern, instances.instances(),
	                                     options);
}

bool Scorer::has_disjoint(const Graph& pattern, const InstanceList& instances,
                          std::size_t minimum, std::uint64_t limit) const {
	if (instances.size() < minimum) {
		return false;
	}
	if (minimum <= 1 || pattern.edges().empty()) {
		return true;
	}
	if (collection_ && num_graphs(instances) >= minimum) {
		return true;
	}
	const Sets sets = vertex_sets(instances);
	if (minimum == 2) {
		return two_disjoint(sets);
	}
	if (many_disjoint(sets, minimum, data_->num_vertices())) {
		return true;
	}
	compression::SelectOptions options = options_;
	options.mode = compression::Mode::non_collapsing; // the count does not depend on it
	options.theoretical = false;
	options.method = Method::auto_;
	options.objective = compression::Objective::size;
	options.limit = limit;
	if (collection_) {
		const Dataset& graphs = *collection_->joined->dataset();
		std::size_t most = 0;
		for (const auto& [i, some] : collection_->joined->lists(instances)) {
			const auto s =
			    compression::select_instances(graphs[i], pattern, some, options);
			most += s.instances.size();
			if (most >= minimum || !s.optimal) {
				return true;
			}
		}
		return false;
	}
	const auto found =
	    compression::select_instances(*data_, pattern, instances.instances(), options);
	return found.instances.size() >= minimum || !found.optimal;
}

} // namespace itgm::mining

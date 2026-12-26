#include "itgm/mining/scoring.hpp"

#include <algorithm>
#include <numeric>
#include <tuple>
#include <unordered_map>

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
	const Sets sets = vertex_sets(instances);
	if (minimum == 2) {
		return two_disjoint(sets);
	}
	std::vector<char> used(at(data_->num_vertices()), 0);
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
	compression::SelectOptions options = options_;
	options.mode = compression::Mode::non_collapsing; // the count does not depend on it
	options.theoretical = false;
	options.method = Method::auto_;
	options.objective = compression::Objective::size;
	options.limit = limit;
	const auto found =
	    compression::select_instances(*data_, pattern, instances.instances(), options);
	return found.instances.size() >= minimum || !found.optimal;
}

} // namespace itgm::mining

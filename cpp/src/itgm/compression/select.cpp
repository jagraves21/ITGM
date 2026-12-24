#include "itgm/compression/select.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <memory>
#include <numeric>
#include <set>
#include <tuple>

#include "itgm/compression/detail/candidates.hpp"
#include "itgm/compression/detail/exact.hpp"
#include "itgm/compression/detail/rewrite.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"

namespace itgm::compression {

namespace {

// x rounded to 6 decimals, like Python's round(x, 6).
double round6(double x) {
	if (!std::isfinite(x) || x == std::floor(x)) {
		return x;
	}
	return std::stod(itgm::detail::format_fixed(x, 6));
}

template <typename T, std::size_t N>
T from_name(const std::string& name, const T (&values)[N], const char* (*name_of)(T),
            const std::string& what) {
	std::string names;
	for (T value : values) {
		if (name == name_of(value)) {
			return value;
		}
		names += (names.empty() ? "" : ", ") + itgm::detail::py_repr(name_of(value));
	}
	throw CompressionError("unknown " + what + " " + itgm::detail::py_repr(name) +
	                       "; expected one of " + names);
}

} // namespace

const char* method_name(Method method) {
	switch (method) {
	case Method::greedy:
		return "greedy";
	case Method::swaps:
		return "swaps";
	case Method::exact:
		return "exact";
	case Method::auto_:
		return "auto";
	}
	return "";
}

Method method_from_name(const std::string& name) {
	return from_name(name, methods, &method_name, "method");
}

const char* objective_name(Objective objective) {
	return objective == Objective::length ? "length" : "size";
}

Objective objective_from_name(const std::string& name) {
	return from_name(name, objectives, &objective_name, "objective");
}

detail::SetScore detail::score(Objective objective, std::int64_t k, double length) {
	const auto size = -static_cast<double>(k);
	return objective == Objective::length ? SetScore(round6(length), size)
	                                      : SetScore(size, round6(length));
}

namespace {

using detail::SetScore;
using detail::Total;

// The searches in one mode. Sets are lists of indices, sorted.
class Search {
public:
	virtual ~Search() = default;
	virtual double length(const std::vector<int>& chosen) = 0;
	virtual std::vector<int> greedy() = 0;
	// Stops at the first change after limit steps, with the best set so far.
	virtual std::vector<int> swaps(std::uint64_t limit) = 0;
	// A best set, given a set to beat. Throws detail::LimitReached.
	virtual std::vector<int> exact(std::vector<int> start, std::uint64_t limit) = 0;
};

// The searches in a mode where the instances' parts of the length add up.
class AdditiveSearch : public Search {
public:
	AdditiveSearch(const Graph& data, const std::vector<Instance>& instances,
	               const Scheme& scheme, const SelectOptions& options)
	    : c_(data, instances, scheme, options.config, options.theoretical),
	      objective_(options.objective),
	      owner_(static_cast<std::size_t>(data.num_vertices()), -1) {
		order_instances();
	}

	double length(const std::vector<int>& chosen) override {
		return c_.length(c_.total(chosen));
	}

	// Takes every instance in order that is disjoint from those taken, and returns
	// the best of the sets reached on the way (and the empty one).
	std::vector<int> greedy() override {
		std::vector<char> used(owner_.size(), 0);
		std::vector<int> taken;
		Total total = c_.zero();
		SetScore best = score(total);
		std::size_t size = 0;
		for (int i : order_) {
			const std::vector<int>& vertices = c_.vertices(i);
			if (std::any_of(vertices.begin(), vertices.end(),
			                [&](int v) { return used[index(v)] != 0; })) {
				continue;
			}
			for (int v : vertices) {
				used[index(v)] = 1;
			}
			taken.push_back(i);
			c_.add(total, i);
			const SetScore s = score(total);
			if (s <= best) {
				best = s;
				size = taken.size();
			}
		}
		taken.resize(size);
		std::sort(taken.begin(), taken.end());
		return taken;
	}

	// Improves greedy's set until no single change does. A change adds an instance,
	// removes the one or two it overlaps, and adds further instances in the room this
	// leaves while each one helps; or it drops an instance. Each change tried is a
	// step, and so is each instance looked at to fill the room.
	std::vector<int> swaps(std::uint64_t limit) override {
		std::set<int> chosen;
		Total state = c_.zero();
		std::fill(owner_.begin(), owner_.end(), -1);
		for (int i : greedy()) {
			chosen.insert(i);
			own(i, i);
			c_.add(state, i);
		}
		SetScore current = score(state);
		std::uint64_t steps = 0;
		for (bool improved = true; improved;) {
			improved = false;
			for (int i : order_) {
				itgm::detail::poll_interrupt();
				if (steps++ >= limit) {
					return {chosen.begin(), chosen.end()};
				}
				Total changed = state;
				IntSet out;
				std::vector<int> into;
				if (chosen.count(i)) {
					out.push_back(i);
					c_.remove(changed, i);
				} else {
					for (int v : c_.vertices(i)) {
						if (owner_[index(v)] >= 0) {
							out.push_back(owner_[index(v)]);
						}
					}
					itgm::detail::make_set(out);
					if (out.size() > 2) {
						continue;
					}
					for (int j : out) {
						c_.remove(changed, j);
					}
					c_.add(changed, i);
					into.push_back(i);
					if (!out.empty()) {
						steps += refill(changed, out, into);
					}
				}
				const SetScore s = score(changed);
				if (!(s < current)) {
					continue;
				}
				for (int j : out) {
					own(j, -1);
					chosen.erase(j);
				}
				for (int j : into) {
					own(j, j);
					chosen.insert(j);
				}
				state = std::move(changed);
				current = s;
				improved = true;
			}
		}
		return {chosen.begin(), chosen.end()};
	}

	std::vector<int> exact(std::vector<int> start, std::uint64_t limit) override {
		auto found = detail::sweep(c_, objective_, score(c_.total(start)), limit);
		return found ? std::move(*found) : std::move(start);
	}

private:
	static std::size_t index(int i) {
		return static_cast<std::size_t>(i);
	}

	SetScore score(const Total& total) {
		return detail::score(objective_, total.key.k, c_.length(total));
	}

	void own(int i, int owner) {
		for (int v : c_.vertices(i)) {
			owner_[index(v)] = owner;
		}
	}

	// The instances, those to try first at the front.
	void order_instances() {
		std::vector<std::tuple<double, double>> keys;
		for (std::size_t i = 0; i < c_.size(); ++i) {
			const int j = static_cast<int>(i);
			const double alone = c_.length(c_.total({j}));
			const auto overlaps = static_cast<double>(c_.overlaps(j));
			keys.push_back(objective_ == Objective::size ? std::tuple(overlaps, alone)
			                                             : std::tuple(alone, overlaps));
			order_.push_back(j);
		}
		std::sort(order_.begin(), order_.end(), [&](int a, int b) {
			return std::tie(keys[index(a)], a) < std::tie(keys[index(b)], b);
		});
		rank_.resize(order_.size());
		for (std::size_t r = 0; r < order_.size(); ++r) {
			rank_[index(order_[r])] = r;
		}
	}

	// Adds instances at the vertices that removing out freed. Returns how many were
	// looked at.
	std::uint64_t refill(Total& state, const IntSet& out, std::vector<int>& into) {
		using itgm::detail::contains;
		std::vector<int> taken = c_.vertices(into[0]);
		const auto is_taken = [&](int v) {
			return std::find(taken.begin(), taken.end(), v) != taken.end();
		};
		std::vector<std::size_t> near;
		for (int i : out) {
			for (int v : c_.vertices(i)) {
				if (!is_taken(v)) {
					for (int j : c_.at(v)) {
						if (!contains(out, j)) {
							near.push_back(rank_[index(j)]);
						}
					}
				}
			}
		}
		std::sort(near.begin(), near.end());
		near.erase(std::unique(near.begin(), near.end()), near.end());
		SetScore best = score(state);
		for (std::size_t r : near) {
			const int j = order_[r];
			const std::vector<int>& vertices = c_.vertices(j);
			if (std::any_of(vertices.begin(), vertices.end(), [&](int v) {
				    const int owner = owner_[index(v)];
				    return is_taken(v) || (owner >= 0 && !contains(out, owner));
			    })) {
				continue;
			}
			Total changed = state;
			c_.add(changed, j);
			const SetScore s = score(changed);
			if (s < best) {
				state = std::move(changed);
				best = s;
				into.push_back(j);
				taken.insert(taken.end(), vertices.begin(), vertices.end());
			}
		}
		return near.size();
	}

	detail::Candidates c_;
	Objective objective_;
	std::vector<int> order_;
	std::vector<std::size_t> rank_; // the place of each instance in order_
	std::vector<int> owner_;        // the chosen instance at each data vertex, or -1
};

// The additive mode whose lengths guide the heuristics in each other mode.
Mode proxy_mode(Mode mode) {
	return mode == Mode::collapsing ? Mode::non_collapsing : Mode::lossless;
}

// The searches in a mode where only whole sets can be measured.
class MeasuredSearch : public Search {
public:
	MeasuredSearch(const Graph& data, const std::vector<Instance>& instances,
	               const Scheme& scheme, const SelectOptions& options)
	    : instances_(instances), num_data_vertices_(data.num_vertices()),
	      objective_(options.objective),
	      measure_(data, scheme, options.config, options.theoretical,
		           std::numeric_limits<std::size_t>::max()),
	      proxy_scheme_(scheme.pattern, scheme.data_type, scheme.alphabets,
		                proxy_mode(scheme.mode), scheme.content),
	      proxy_(data, instances, proxy_scheme_, options) {}

	double length(const std::vector<int>& chosen) override {
		std::vector<Instance> list;
		for (int i : chosen) {
			list.push_back(instances_[static_cast<std::size_t>(i)]);
		}
		return measure_(list);
	}

	std::vector<int> greedy() override {
		return best({{}, proxy_.greedy()});
	}

	std::vector<int> swaps(std::uint64_t limit) override {
		return best({{}, proxy_.greedy(), proxy_.swaps(limit)});
	}

	std::vector<int> exact(std::vector<int> start, std::uint64_t limit) override {
		limit /= steps_per_set;
		// Reach the limit, if there are too many sets, before measuring any.
		detail::enumerate_sets(instances_, num_data_vertices_, limit,
		                       [](const std::vector<int>&) {});
		std::vector<int> found = std::move(start);
		SetScore lowest = score(found);
		detail::enumerate_sets(instances_, num_data_vertices_, limit,
		                       [&](const std::vector<int>& chosen) {
			                       const SetScore s = score(chosen);
			                       if (s < lowest) {
				                       lowest = s;
				                       found = chosen;
			                       }
		                       });
		return found;
	}

private:
	SetScore score(const std::vector<int>& chosen) {
		return detail::score(objective_, static_cast<std::int64_t>(chosen.size()),
		                     length(chosen));
	}

	// The first of the sets with the lowest score.
	std::vector<int> best(std::vector<std::vector<int>> sets) {
		std::size_t at = 0;
		SetScore lowest = score(sets[0]);
		for (std::size_t i = 1; i < sets.size(); ++i) {
			const SetScore s = score(sets[i]);
			if (s < lowest) {
				lowest = s;
				at = i;
			}
		}
		return std::move(sets[at]);
	}

	const std::vector<Instance>& instances_;
	int num_data_vertices_;
	Objective objective_;
	detail::Measurer measure_;
	Scheme proxy_scheme_;
	AdditiveSearch proxy_;
};

// One instance for each set of vertices and edges, in a fixed order: the one that is
// shortest by itself, since extra labels can cost differently when the pattern is
// laid over the same elements in another way.
std::vector<Instance> distinct(std::vector<Instance> instances,
                               detail::Measurer& measure) {
	std::sort(instances.begin(), instances.end());
	instances.erase(std::unique(instances.begin(), instances.end()), instances.end());
	std::map<std::pair<std::vector<int>, std::vector<int>>, std::vector<std::size_t>>
	    groups;
	for (std::size_t i = 0; i < instances.size(); ++i) {
		std::pair key(instances[i].vertices, instances[i].edges);
		std::sort(key.first.begin(), key.first.end());
		std::sort(key.second.begin(), key.second.end());
		groups[std::move(key)].push_back(i);
	}
	std::vector<Instance> out;
	for (const auto& item : groups) {
		const std::vector<std::size_t>& group = item.second;
		std::size_t best = group[0];
		if (group.size() > 1) {
			double least = measure({instances[best]});
			for (std::size_t j = 1; j < group.size(); ++j) {
				const double length = measure({instances[group[j]]});
				if (length < least) {
					least = length;
					best = group[j];
				}
			}
		}
		out.push_back(std::move(instances[best]));
	}
	return out;
}

} // namespace

Selection select_instances(const Graph& data, const Graph& pattern,
                           const std::vector<Instance>& given,
                           const SelectOptions& options) {
	const std::uint64_t limit = options.limit.value_or(
	    options.method == Method::auto_ ? auto_limit : exact_limit);
	const Scheme scheme = detail::prepare(data, pattern, {}, options.mode,
	                                      options.graph_type, options.check);
	for (std::size_t i = 0; i < given.size(); ++i) {
		itgm::detail::poll_interrupt();
		try {
			if (options.check) {
				check_instances(data, pattern, {given[i]}, scheme.data_type);
			} else {
				check_shapes(data, pattern, {given[i]});
			}
		} catch (const CompressionError& exc) {
			throw CompressionError("candidate " + std::to_string(i) + ": " +
			                       exc.what());
		}
	}
	detail::Measurer measure(data, scheme, options.config, options.theoretical,
	                         given.size());
	const std::vector<Instance> instances = distinct(given, measure);

	std::unique_ptr<Search> search;
	if (scheme.mode == Mode::collapsing || scheme.mode == Mode::lossless_ports) {
		search = std::make_unique<MeasuredSearch>(data, instances, scheme, options);
	} else {
		search = std::make_unique<AdditiveSearch>(data, instances, scheme, options);
	}
	Selection out;
	std::vector<int> chosen;
	if (options.method == Method::greedy) {
		out.method = Method::greedy;
		chosen = search->greedy();
	} else {
		out.method = Method::swaps;
		chosen = search->swaps(options.method == Method::auto_
		                           ? auto_swaps_limit
		                           : std::numeric_limits<std::uint64_t>::max());
		if (options.method != Method::swaps) {
			try {
				chosen = search->exact(chosen, limit);
				out.method = Method::exact;
				out.optimal = true;
			} catch (const detail::LimitReached&) {
				if (options.method == Method::exact) {
					throw CompressionError(
					    "the exact search needs more than " + std::to_string(limit) +
					    " steps for " + std::to_string(instances.size()) +
					    " instances; raise limit, or use method 'swaps'");
				}
			}
		}
	}
	for (int i : chosen) {
		out.instances.push_back(instances[static_cast<std::size_t>(i)]);
	}
	out.length = search->length(chosen);
	return out;
}

} // namespace itgm::compression

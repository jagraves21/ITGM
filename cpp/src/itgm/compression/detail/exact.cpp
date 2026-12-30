#include "itgm/compression/detail/exact.hpp"

#include <limits>
#include <set>
#include <unordered_map>

#include "itgm/detail/sets.hpp"

namespace itgm::compression::detail {

namespace {

using itgm::detail::make_set;

constexpr double infinity = std::numeric_limits<double>::infinity();

// The vertices of the instances, each with the instances whose first vertex it is.
// The next vertex is always one that adds the fewest vertices to the frontier, among
// the frontier if it is not empty.
class VertexOrder {
public:
	explicit VertexOrder(const Candidates& c)
	    : c_(c), near_(static_cast<std::size_t>(c.num_data_vertices())),
	      state_(near_.size(), State::waiting) {
		for (int v = 0; v < c.num_data_vertices(); ++v) {
			if (c.at(v).empty()) {
				continue;
			}
			std::vector<int>& near = near_[static_cast<std::size_t>(v)];
			for (int i : c.at(v)) {
				near.insert(near.end(), c.vertices(i).begin(), c.vertices(i).end());
			}
			make_set(near);
			waiting_.push_back(v);
		}
		std::stable_sort(waiting_.begin(), waiting_.end(), [&](int a, int b) {
			return near_[static_cast<std::size_t>(a)].size() <
			       near_[static_cast<std::size_t>(b)].size();
		});
	}

	// The next vertex, or -1; first receives its instances.
	int next(std::vector<int>& first) {
		int v = -1;
		if (!frontier_.empty()) {
			std::size_t fewest = 0;
			for (int u : frontier_) {
				std::size_t added = 0;
				for (int w : near_[static_cast<std::size_t>(u)]) {
					added += state(w) == State::waiting ? 1U : 0U;
				}
				if (v < 0 || added < fewest) {
					fewest = added;
					v = u;
				}
			}
			frontier_.erase(v);
		} else {
			while (at_ < waiting_.size() && state(waiting_[at_]) != State::waiting) {
				++at_;
			}
			if (at_ == waiting_.size()) {
				return -1;
			}
			v = waiting_[at_++];
		}
		first.clear();
		for (int i : c_.at(v)) {
			const auto& vertices = c_.vertices(i);
			if (std::none_of(vertices.begin(), vertices.end(),
			                 [&](int u) { return state(u) == State::done; })) {
				first.push_back(i);
			}
		}
		state(v) = State::done;
		for (int u : near_[static_cast<std::size_t>(v)]) {
			if (state(u) == State::waiting) {
				state(u) = State::frontier;
				frontier_.insert(u);
			}
		}
		return v;
	}

private:
	enum class State : char { waiting, frontier, done };

	State& state(int v) {
		return state_[static_cast<std::size_t>(v)];
	}

	const Candidates& c_;
	std::vector<std::vector<int>> near_; // the vertices of the instances at each vertex
	std::vector<State> state_;
	std::vector<int> waiting_;
	std::size_t at_ = 0;
	std::set<int> frontier_;
};

// A set of small numbers, as bits. The last word is never 0.
using Mask = std::vector<std::uint64_t>;

void set_bit(Mask& mask, std::size_t bit) {
	if (mask.size() <= bit / 64) {
		mask.resize(bit / 64 + 1, 0);
	}
	mask[bit / 64] |= std::uint64_t{1} << (bit % 64);
}

bool has_bit(const Mask& mask, std::size_t bit) {
	return bit / 64 < mask.size() && (mask[bit / 64] >> (bit % 64) & 1U) != 0;
}

void clear_bit(Mask& mask, std::size_t bit) {
	if (bit / 64 < mask.size()) {
		mask[bit / 64] &= ~(std::uint64_t{1} << (bit % 64));
		while (!mask.empty() && mask.back() == 0) {
			mask.pop_back();
		}
	}
}

bool disjoint(const Mask& a, const Mask& b) {
	for (std::size_t i = 0; i < std::min(a.size(), b.size()); ++i) {
		if (a[i] & b[i]) {
			return false;
		}
	}
	return true;
}

Mask join(const Mask& a, const Mask& b) {
	Mask out = a.size() < b.size() ? b : a;
	const Mask& other = a.size() < b.size() ? a : b;
	for (std::size_t i = 0; i < other.size(); ++i) {
		out[i] |= other[i];
	}
	return out;
}

// One vertex's partial choices. Those with the same count and change share a total.
class Layer {
public:
	struct Totals {
		Key key;
		// A cost that is surely low enough to keep, and one from which on a partial
		// choice is surely hopeless.
		double keep = -1;
		double drop = infinity;
	};
	struct State {
		Mask used;
		int total;
		double cost;
		int chosen; // the last link of the chosen instances, or -1
	};

	std::vector<Totals> totals;
	std::vector<State> states;

	// The number of a total.
	int total(Key key) {
		const auto [it, inserted] =
		    total_index_.try_emplace(std::move(key), static_cast<int>(totals.size()));
		if (inserted) {
			totals.push_back({it->first, -1, infinity});
		}
		return it->second;
	}
	// The state with these vertices used and this total, or nullptr.
	State* find(const Mask& used, int total) {
		const auto it = state_index_.find({used, total});
		return it == state_index_.end() ? nullptr : &states[it->second];
	}
	void insert(State state) {
		state_index_.emplace(std::pair(state.used, state.total), states.size());
		states.push_back(std::move(state));
	}

private:
	struct Hash {
		std::size_t operator()(const std::pair<Mask, int>& key) const {
			auto seed = static_cast<std::size_t>(key.second);
			itgm::detail::hash_items(seed, key.first);
			return seed;
		}
	};
	std::unordered_map<Key, int, KeyHash> total_index_;
	std::unordered_map<std::pair<Mask, int>, std::size_t, Hash> state_index_;
};

} // namespace

std::optional<std::vector<int>> sweep(Candidates& c, Objective objective, SetScore best,
                                      std::uint64_t limit) {
	Steps steps(limit);
	const auto p = static_cast<std::size_t>(c.pattern_vertices());
	// The least cost per vertex, to bound the cost of the instances still to come.
	std::vector<double> share(static_cast<std::size_t>(c.num_data_vertices()));
	std::vector<double> shares;
	for (std::size_t v = 0; v < share.size(); ++v) {
		double least = infinity;
		for (int i : c.at(static_cast<int>(v))) {
			least = std::min(least, c.cost(i));
		}
		if (least < infinity) {
			share[v] = least / static_cast<double>(p);
			shares.push_back(share[v]);
		}
	}
	std::sort(shares.begin(), shares.end());
	const double slack = 1e-6; // against rounding in the shares and in lengths

	// The bit of each frontier vertex in the masks, or -1.
	std::vector<int> slot(share.size(), -1);
	std::set<int> free_slots;
	int num_slots = 0;

	// The chosen instances, as linked lists: (the link before, an instance).
	std::vector<std::pair<int, int>> links;
	Layer layer;
	layer.insert({{}, layer.total(c.zero().key), 0, -1});
	std::size_t hint = 0; // how many more instances last gave a bound below best

	struct Choice {
		Mask mask;
		int instance;
	};
	VertexOrder order(c);
	std::vector<int> first;
	std::vector<double> to_come;
	for (int v = order.next(first); v >= 0; v = order.next(first)) {
		shares.erase(std::lower_bound(shares.begin(), shares.end(),
		                              share[static_cast<std::size_t>(v)]));
		// to_come[j]: the least cost of j more instances.
		to_come.assign(1, 0);
		double sum = 0;
		for (std::size_t j = 0; j < shares.size(); ++j) {
			sum += shares[j];
			if ((j + 1) % p == 0) {
				to_come.push_back(sum);
			}
		}
		const int bit = slot[static_cast<std::size_t>(v)];
		std::vector<Choice> choices;
		for (int i : first) {
			Choice choice{{}, i};
			for (int u : c.vertices(i)) {
				if (u == v) {
					continue;
				}
				int& at = slot[static_cast<std::size_t>(u)];
				if (at < 0) {
					if (free_slots.empty()) {
						at = num_slots++;
					} else {
						at = *free_slots.begin();
						free_slots.erase(free_slots.begin());
					}
				}
				set_bit(choice.mask, static_cast<std::size_t>(at));
			}
			choices.push_back(std::move(choice));
		}
		if (bit >= 0) {
			free_slots.insert(bit);
			slot[static_cast<std::size_t>(v)] = -1;
		}

		Layer next;
		const auto hopeless = [&](int total, double cost) {
			Layer::Totals& t = next.totals[static_cast<std::size_t>(total)];
			if (cost <= t.keep) {
				return false;
			}
			if (cost >= t.drop) {
				return true;
			}
			const std::size_t top = to_come.size() - 1;
			const auto worth_keeping = [&](std::size_t more) {
				steps.take();
				const auto extra = static_cast<std::int64_t>(more);
				const double least =
				    c.least_graph_length(t.key, extra) + to_come[more] - slack;
				if (score(objective, t.key.k + extra, least + cost) < best) {
					t.keep = cost;
					hint = more;
					return true;
				}
				return false;
			};
			// Likely to show at once that it is worth keeping.
			const std::size_t start = std::min(hint, top);
			if (worth_keeping(start)) {
				return false;
			}
			for (std::size_t more = top; more > start; --more) {
				if (worth_keeping(more)) {
					return false;
				}
			}
			for (std::size_t more = start; more-- > 0;) {
				if (worth_keeping(more)) {
					return false;
				}
			}
			t.drop = cost;
			return true;
		};
		const auto consider = [&](Mask used, Key key, double cost, int before,
		                          int instance) {
			const int total = next.total(std::move(key));
			Layer::State* old = next.find(used, total);
			if ((old && old->cost <= cost) || hopeless(total, cost)) {
				return;
			}
			int chosen = before;
			if (instance >= 0) {
				chosen = static_cast<int>(links.size());
				links.emplace_back(before, instance);
			}
			if (old) {
				old->cost = cost;
				old->chosen = chosen;
			} else {
				next.insert({std::move(used), total, cost, chosen});
			}
		};
		for (const Layer::State& state : layer.states) {
			steps.take();
			const Key& key = layer.totals[static_cast<std::size_t>(state.total)].key;
			Mask without = state.used;
			bool is_used = false;
			if (bit >= 0) {
				is_used = has_bit(without, static_cast<std::size_t>(bit));
				clear_bit(without, static_cast<std::size_t>(bit));
			}
			consider(std::move(without), key, state.cost, state.chosen, -1);
			if (is_used) {
				continue;
			}
			for (const Choice& choice : choices) {
				if (!disjoint(state.used, choice.mask)) {
					continue;
				}
				steps.take();
				Total total{key, state.cost};
				c.add(total, choice.instance);
				consider(join(state.used, choice.mask), std::move(total.key),
				         total.cost, state.chosen, choice.instance);
			}
		}
		layer = std::move(next);
	}

	std::optional<std::vector<int>> found;
	for (const Layer::State& state : layer.states) {
		const Key& key = layer.totals[static_cast<std::size_t>(state.total)].key;
		const SetScore s = score(objective, key.k, c.graph_length(key) + state.cost);
		if (s < best) {
			best = s;
			found.emplace();
			for (int at = state.chosen; at >= 0;) {
				const auto& link = links[static_cast<std::size_t>(at)];
				found->push_back(link.second);
				at = link.first;
			}
		}
	}
	if (found) {
		std::sort(found->begin(), found->end());
	}
	return found;
}

} // namespace itgm::compression::detail

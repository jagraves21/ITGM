#include "itgm/mining/detail/waiting.hpp"

#include <algorithm>
#include <cstdint>
#include <iterator>
#include <unordered_map>
#include <utility>

namespace itgm::mining::detail {

namespace {

// The first one of a heap is the largest.
struct Later {
	bool operator()(const Item& a, const Item& b) const {
		return b < a;
	}
};

// Pointers to the items in a container, by ID.
template <typename Container, typename Pointer>
std::vector<const Item*> by_id(const Container& container, Pointer&& pointer) {
	std::vector<const Item*> out;
	for (const auto& x : container) {
		out.push_back(pointer(x));
	}
	std::sort(out.begin(), out.end(),
	          [](const Item* a, const Item* b) { return a->known.id < b->known.id; });
	return out;
}

class BestFirst : public Waiting {
public:
	std::size_t size() const override {
		return heap_.size();
	}
	void add(std::vector<Item> items, std::optional<int> /*parent*/,
	         const std::set<int>& /*children*/) override {
		for (Item& x : items) {
			heap_.push_back(std::move(x));
			std::push_heap(heap_.begin(), heap_.end(), Later{});
		}
	}
	Item& next() override {
		return heap_.front();
	}
	Item take() override {
		std::pop_heap(heap_.begin(), heap_.end(), Later{});
		Item out = std::move(heap_.back());
		heap_.pop_back();
		return out;
	}
	std::vector<const Item*> items() const override {
		return by_id(heap_, [](const Item& x) { return &x; });
	}
	void restore(std::vector<Item> items, const std::vector<FoundPattern>& /*found*/,
	             const std::optional<Walks>& /*walks*/) override {
		heap_ = std::move(items);
		std::make_heap(heap_.begin(), heap_.end(), Later{});
	}

private:
	std::vector<Item> heap_;
};

class DepthFirst : public Waiting {
public:
	std::size_t size() const override {
		return stack_.size();
	}
	void add(std::vector<Item> items, std::optional<int> /*parent*/,
	         const std::set<int>& /*children*/) override {
		std::move(items.rbegin(), items.rend(), std::back_inserter(stack_));
	}
	Item& next() override {
		return stack_.back();
	}
	Item take() override {
		Item out = std::move(stack_.back());
		stack_.pop_back();
		return out;
	}
	std::vector<const Item*> items() const override {
		std::vector<const Item*> out;
		for (const Item& x : stack_) {
			out.push_back(&x);
		}
		return out;
	}
	void restore(std::vector<Item> items, const std::vector<FoundPattern>& /*found*/,
	             const std::optional<Walks>& /*walks*/) override {
		stack_ = std::move(items);
	}

private:
	std::vector<Item> stack_;
};

// Random numbers that are the same in Python and C++: SplitMix64, by G. L. Steele, D.
// Lea and C. H. Flood, "Fast Splittable Pseudorandom Number Generators" (2014).
class Random {
public:
	explicit Random(std::uint64_t seed) : state_(seed) {}

	// A number from 0 to n - 1, for an n of at most 32 bits.
	std::size_t below(std::size_t n) {
		state_ += 0x9E3779B97F4A7C15U;
		std::uint64_t x = state_;
		x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9U;
		x = (x ^ (x >> 27)) * 0x94D049BB133111EBU;
		x ^= x >> 31;
		return static_cast<std::size_t>(((x >> 32) * std::uint64_t{n}) >> 32);
	}
	std::uint64_t state() const {
		return state_;
	}

private:
	std::uint64_t state_;
};

// A pattern is open while it waits or has an open child. A walk goes only through open
// patterns, so it always ends at a waiting one, and in the end every pattern is
// extended.
class RandomWalks : public Waiting {
public:
	RandomWalks(std::uint64_t seed, int draws) : random_(seed), draws_(draws) {}

	bool needs_children() const override {
		return true;
	}
	std::size_t size() const override {
		return items_.size();
	}

	void add(std::vector<Item> items, std::optional<int> parent,
	         const std::set<int>& children) override {
		for (Item& x : items) {
			const int id = x.known.id;
			open_.emplace(id, Open{x.rank, {}, {}});
			items_.emplace(id, std::move(x));
		}
		std::vector<int> there; // sorted
		for (int id : children) {
			const auto it = open_.find(id);
			if (it != open_.end()) {
				there.push_back(id);
				it->second.parents.push_back(parent.value_or(start));
			}
		}
		if (!parent) {
			start_.insert(start_.end(), there.begin(), there.end());
		} else if (there.empty()) {
			close(*parent);
			at_ = start;
		} else {
			open_.at(*parent).children = std::move(there);
			at_ = *parent;
		}
	}

	Item& next() override {
		if (!next_) {
			int at = at_;
			while (items_.count(at) == 0) {
				// The place that the walk had reached can have been closed since.
				const auto it = open_.find(at);
				at = choose(it == open_.end() ? start_ : it->second.children);
			}
			next_ = at;
		}
		return items_.at(*next_);
	}

	Item take() override {
		Item out = std::move(next());
		items_.erase(*next_);
		next_.reset();
		return out;
	}

	void left_out(int id) override {
		close(id);
		at_ = start;
	}

	std::vector<const Item*> items() const override {
		return by_id(items_, [](const auto& x) { return &x.second; });
	}

	std::optional<Walks> walks() const override {
		Walks out;
		out.random = random_.state();
		if (at_ != start) {
			out.at = at_;
		}
		out.next = next_;
		out.start = start_;
		for (const auto& [id, open] : open_) {
			if (!open.children.empty()) {
				out.children.emplace(id, open.children);
			}
		}
		return out;
	}

	void restore(std::vector<Item> items, const std::vector<FoundPattern>& found,
	             const std::optional<Walks>& walks) override {
		random_ = Random(walks->random);
		at_ = walks->at.value_or(start);
		next_ = walks->next;
		start_ = walks->start;
		for (Item& x : items) {
			open_.emplace(x.known.id, Open{x.rank, {}, {}});
			items_.emplace(x.known.id, std::move(x));
		}
		for (const auto& [id, children] : walks->children) {
			const FoundPattern& x = found.at(static_cast<std::size_t>(id));
			open_.emplace(id, Open{Rank(x), children, {}});
		}
		for (int id : start_) {
			open_.at(id).parents.push_back(start);
		}
		for (const auto& [parent, children] : walks->children) {
			for (int id : children) {
				open_.at(id).parents.push_back(parent);
			}
		}
	}

private:
	// Stands for the start of every walk among the IDs of patterns.
	static constexpr int start = -1;

	struct Open {
		Rank rank;
		std::vector<int> children; // the open ones, sorted
		std::vector<int> parents;
	};

	// Draws some of these patterns, and gives the best of those.
	int choose(const std::vector<int>& there) {
		int best = there[random_.below(there.size())];
		for (int i = 1; i < draws_; ++i) {
			const int other = there[random_.below(there.size())];
			const Rank& a = open_.at(other).rank;
			const Rank& b = open_.at(best).rank;
			if (a < b || (!(b < a) && other < best)) {
				best = other;
			}
		}
		return best;
	}

	// Nothing that comes from this pattern is left to extend.
	void close(int id) {
		std::vector<int> closed = {id};
		while (!closed.empty()) {
			const int child = closed.back();
			closed.pop_back();
			const std::vector<int> parents = std::move(open_.at(child).parents);
			open_.erase(child);
			for (int parent : parents) {
				std::vector<int>& siblings =
				    parent == start ? start_ : open_.at(parent).children;
				siblings.erase(
				    std::lower_bound(siblings.begin(), siblings.end(), child));
				if (siblings.empty() && parent != start) {
					closed.push_back(parent);
				}
			}
		}
	}

	Random random_;
	int draws_;
	std::unordered_map<int, Item> items_; // the waiting patterns
	std::unordered_map<int, Open> open_;
	std::vector<int> start_; // the open single vertices and edges, sorted
	int at_ = start;         // where the walk is: a pattern that was extended
	std::optional<int> next_;
};

} // namespace

std::unique_ptr<Waiting> waiting_for(const Settings& settings) {
	switch (settings.search) {
	case SearchBy::best_first:
		return std::make_unique<BestFirst>();
	case SearchBy::random:
		return std::make_unique<RandomWalks>(settings.seed.value_or(0),
		                                     settings.draws.value_or(default_draws));
	default:
		return std::make_unique<DepthFirst>();
	}
}

} // namespace itgm::mining::detail

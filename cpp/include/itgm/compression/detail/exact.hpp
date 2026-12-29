// itgm/compression/detail/exact.hpp -- exact searches for the best disjoint set of
// instances (not public API).
//
// sweep works in the additive modes (see candidates.hpp). It goes through the data's
// vertices one at a time. At each vertex it either leaves it out or covers it with an
// instance whose other vertices are still free, so every disjoint set is reached
// exactly once. Two partial choices can be continued in the same ways when they use
// the same vertices among those still to come (the frontier), and they then score the
// same if their numbers of instances and summed changes also agree, up to the
// difference in cost. So only the cheapest of them is kept. Partial choices that
// cannot beat a known score even in the best case are dropped.
//
// enumerate_sets tries every disjoint set, for the modes in which instances affect
// each other's cost.
#pragma once

#include <algorithm>
#include <cstdint>
#include <optional>
#include <utility>
#include <vector>

#include "itgm/compression/detail/candidates.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/interrupt.hpp"

namespace itgm::compression::detail {

// Lower is better.
using SetScore = std::pair<double, double>;

// x rounded to 6 decimals, like Python's round(x, 6).
double round6(double x);

// The score of k instances with this length.
SetScore score(Objective objective, std::int64_t k, double length);

// Thrown when a search takes more steps than allowed.
struct LimitReached {};

class Steps {
public:
	explicit Steps(std::uint64_t limit) : left_(limit) {}

	void take() {
		if (left_ == 0) {
			throw LimitReached();
		}
		--left_;
		itgm::detail::poll_interrupt();
	}

private:
	std::uint64_t left_;
};

// The instances of a disjoint set that scores below best, and lowest of all, or
// nullopt if no set scores below best. Throws LimitReached after limit steps (partial
// choices made and bounds computed).
std::optional<std::vector<int>> sweep(Candidates& c, Objective objective, SetScore best,
                                      std::uint64_t limit);

// Calls visit with every disjoint set of instances, the empty one included, as sorted
// indices. Throws LimitReached after limit sets.
template <typename Visit>
void enumerate_sets(const std::vector<Instance>& instances, int num_data_vertices,
                    std::uint64_t limit, Visit visit) {
	Steps steps(limit);
	std::vector<char> used(static_cast<std::size_t>(num_data_vertices), 0);
	std::vector<int> chosen;
	const auto vertices = [&](std::size_t j) -> const std::vector<int>& {
		return instances[j].vertices;
	};
	const auto mark = [&](std::size_t j, char value) {
		for (int v : vertices(j)) {
			used[static_cast<std::size_t>(v)] = value;
		}
	};
	const auto is_free = [&](std::size_t j) {
		return std::none_of(vertices(j).begin(), vertices(j).end(), [&](int v) {
			return used[static_cast<std::size_t>(v)] != 0;
		});
	};
	steps.take();
	visit(chosen);
	std::size_t i = 0; // the next instance to try adding
	while (true) {
		while (i < instances.size() && !is_free(i)) {
			++i;
		}
		if (i < instances.size()) {
			chosen.push_back(static_cast<int>(i));
			mark(i, 1);
			steps.take();
			visit(chosen);
		} else if (chosen.empty()) {
			return;
		} else {
			i = static_cast<std::size_t>(chosen.back());
			chosen.pop_back();
			mark(i, 0);
		}
		++i;
	}
}

} // namespace itgm::compression::detail

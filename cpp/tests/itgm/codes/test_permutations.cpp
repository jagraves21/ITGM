// Tests for cpp/src/itgm/codes/permutations.cpp
#include <doctest/doctest.h>

#include <algorithm>
#include <set>
#include <vector>

#include "itgm/codes/permutations.hpp"

using namespace itgm::codes;

TEST_CASE("compose, inverse and identity") {
	const Permutation a{1, 2, 0, 3};
	const Permutation b{0, 3, 2, 1};
	CHECK(compose(a, b) == Permutation{1, 3, 0, 2}); // first b, then a
	CHECK(inverse(a) == Permutation{2, 0, 1, 3});
	CHECK(compose(a, inverse(a)) == identity(4));
	CHECK(identity(0).empty());
}

TEST_CASE("reduced keeps the group with few generators") {
	Permutation a = identity(5);
	std::vector<Permutation> everything;
	do {
		everything.push_back(a);
	} while (std::next_permutation(a.begin(), a.end()));
	const auto kept = reduced(everything, 5);
	CHECK(kept.size() == 10);
	std::set<Permutation> group{identity(5)};
	for (std::size_t before = 0; before != group.size();) {
		before = group.size();
		for (const Permutation& b : std::set<Permutation>(group)) {
			for (const Permutation& c : kept) {
				group.insert(compose(c, b));
			}
		}
	}
	CHECK(group.size() == 120);
	CHECK(reduced({{0, 1, 2}}, 3).empty());
}

#include "itgm/codes/permutations.hpp"

#include <cstddef>
#include <map>
#include <numeric>
#include <utility>

namespace itgm::codes {

namespace {

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

} // namespace

Permutation identity(int n) {
	Permutation a(at(n));
	std::iota(a.begin(), a.end(), 0);
	return a;
}

Permutation compose(const Permutation& a, const Permutation& b) {
	Permutation out;
	out.reserve(b.size());
	for (int x : b) {
		out.push_back(a[at(x)]);
	}
	return out;
}

Permutation inverse(const Permutation& a) {
	Permutation out(a.size());
	for (std::size_t x = 0; x < a.size(); ++x) {
		out[at(a[x])] = static_cast<int>(x);
	}
	return out;
}

std::vector<Permutation> reduced(const std::vector<Permutation>& generators, int n) {
	// One permutation is kept for each pair of the first point moved and where it goes,
	// with its inverse. A second one with the same pair is replaced by its product with
	// the inverse of the first, which moves only later points.
	std::map<std::pair<int, int>, std::pair<Permutation, Permutation>> kept;
	for (Permutation a : generators) {
		while (true) {
			int x = 0;
			while (x < n && a[at(x)] == x) {
				++x;
			}
			if (x == n) {
				break;
			}
			const std::pair key(x, a[at(x)]);
			const auto it = kept.find(key);
			if (it == kept.end()) {
				Permutation back = inverse(a);
				kept.emplace(key, std::pair(std::move(a), std::move(back)));
				break;
			}
			a = compose(it->second.second, a);
		}
	}
	std::vector<Permutation> out;
	out.reserve(kept.size());
	for (auto& item : kept) {
		out.push_back(std::move(item.second.first));
	}
	return out;
}

} // namespace itgm::codes

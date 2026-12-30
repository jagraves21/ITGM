// itgm/detail/sets.hpp -- operations on sorted vectors used as sets (not public
// API).
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iterator>
#include <vector>

namespace itgm::detail {

using Set = std::vector<int>;

inline bool contains(const Set& s, int x) {
	return std::binary_search(s.begin(), s.end(), x);
}

// Whether a is a subset of b.
inline bool is_subset(const Set& a, const Set& b) {
	return std::includes(b.begin(), b.end(), a.begin(), a.end());
}

inline Set set_difference(const Set& a, const Set& b) {
	Set out;
	std::set_difference(a.begin(), a.end(), b.begin(), b.end(),
	                    std::back_inserter(out));
	return out;
}

inline Set set_union(const Set& a, const Set& b) {
	Set out;
	std::set_union(a.begin(), a.end(), b.begin(), b.end(), std::back_inserter(out));
	return out;
}

// Sorts items and drops repeats.
inline void make_set(Set& items) {
	std::sort(items.begin(), items.end());
	items.erase(std::unique(items.begin(), items.end()), items.end());
}

// A sorted subset of 0 .. n-1 as ints, which must hold them.
inline IntSet to_int_set(const std::vector<std::uint64_t>& subset) {
	IntSet out;
	out.reserve(subset.size());
	for (const std::uint64_t x : subset) {
		out.push_back(static_cast<int>(x));
	}
	return out;
}

// Mixes the ints of items into seed (for hash tables).
template <typename Items>
void hash_items(std::size_t& seed, const Items& items) {
	for (auto x : items) {
		seed ^= static_cast<std::size_t>(x) +
		        static_cast<std::size_t>(0x9e3779b97f4a7c15ULL) + (seed << 6) +
		        (seed >> 2);
	}
}

} // namespace itgm::detail

// itgm/detail/sets.hpp -- operations on sorted vectors used as sets (not public
// API).
#pragma once

#include <algorithm>
#include <cstddef>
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

// Mixes the ints of items into seed (for hash tables).
template <typename Items>
void hash_items(std::size_t& seed, const Items& items) {
	for (auto x : items) {
		seed ^= static_cast<std::size_t>(x) + 0x9e3779b97f4a7c15ULL + (seed << 6) +
		        (seed >> 2);
	}
}

} // namespace itgm::detail

#include "itgm/mining/places.hpp"

#include <algorithm>
#include <map>
#include <numeric>
#include <tuple>

#include "itgm/codes/canonical.hpp"
#include "itgm/detail/sets.hpp"

namespace itgm::mining {

namespace {

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

Permutation identity(int n) {
	Permutation a(at(n));
	std::iota(a.begin(), a.end(), 0);
	return a;
}

// Generators of every permutation of 0 .. n-1 that moves points only inside a group.
void add_swaps(std::vector<Permutation>& out,
               const std::vector<std::vector<int>>& groups, int n) {
	for (const std::vector<int>& group : groups) {
		for (std::size_t i = 1; i < group.size(); ++i) {
			Permutation a = identity(n);
			std::swap(a[at(group[i - 1])], a[at(group[i])]);
			out.push_back(std::move(a));
		}
	}
}

// Puts items with equal keys together; the groups go in order of their first items.
template <typename Key>
class Groups {
public:
	void add(const Key& key, int item) {
		const auto [it, fresh] = index_.try_emplace(key, groups_.size());
		if (fresh) {
			groups_.emplace_back();
		}
		groups_[it->second].push_back(item);
	}
	const std::vector<std::vector<int>>& groups() const {
		return groups_;
	}

private:
	std::map<Key, std::size_t> index_;
	std::vector<std::vector<int>> groups_;
};

} // namespace

bool operator<(const Place& a, const Place& b) {
	return std::tie(a.kind, a.inside, a.outside) <
	       std::tie(b.kind, b.inside, b.outside);
}

std::size_t PlaceHash::operator()(const Place& place) const {
	std::size_t seed = static_cast<std::size_t>(place.kind);
	for (const auto& [x, role] : place.inside) {
		detail::hash_items(seed, std::initializer_list<int>{x, role});
	}
	detail::hash_items(seed, place.outside);
	return seed;
}

Ends edge_ends(const Edge& edge) {
	Ends out;
	if (!edge.is_directed()) {
		for (int v : edge.vertices()) {
			out.emplace_back(v, member);
		}
		return out;
	}
	for (int v : edge.all_vertices()) {
		const bool in_head = detail::contains(edge.head(), v);
		const bool in_tail = detail::contains(edge.tail(), v);
		out.emplace_back(v, in_head ? (in_tail ? both : head) : tail);
	}
	return out;
}

Ends move_ends(const Ends& ends, const Permutation& a) {
	Ends out;
	out.reserve(ends.size());
	for (const auto& [x, role] : ends) {
		out.emplace_back(a[at(x)], role);
	}
	std::sort(out.begin(), out.end());
	return out;
}

Place move_place(const Place& place, const Permutation& a) {
	return {place.kind, move_ends(place.inside, a), place.outside};
}

// -- permutations -------------------------------------------------------------------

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

Orbit::Orbit(const Place& place, const std::vector<Permutation>& generators, int n) {
	places_.push_back(place);
	by_.push_back(identity(n));
	index_.emplace(place, 0);
	for (std::size_t i = 0; i < places_.size(); ++i) {
		for (const Permutation& a : generators) {
			Place moved = move_place(places_[i], a);
			if (index_.emplace(moved, places_.size()).second) {
				places_.push_back(std::move(moved));
				by_.push_back(compose(a, by_[i]));
			}
		}
	}
}

const Permutation* Orbit::find(const Place& place) const {
	const auto it = index_.find(place);
	return it == index_.end() ? nullptr : &by_[it->second];
}

std::vector<Permutation> stabilizer(const Orbit& reached,
                                    const std::vector<Permutation>& generators, int n) {
	std::vector<Permutation> found;
	for (std::size_t i = 0; i < reached.size(); ++i) {
		for (const Permutation& a : generators) {
			const Permutation& to = *reached.find(move_place(reached.places()[i], a));
			found.push_back(compose(inverse(to), compose(a, reached.by(i))));
		}
	}
	return reduced(found, n);
}

// -- automorphisms ------------------------------------------------------------------

std::vector<Permutation> canonical_generators(const Graph& pattern) {
	return reduced(codes::automorphism_generators(pattern), pattern.num_vertices());
}

std::vector<Permutation> edge_generators(const Graph& pattern) {
	const int n = pattern.num_vertices();
	std::vector<int> roles(at(n), -1);
	if (!pattern.edges().empty()) {
		for (const auto& [x, role] : edge_ends(pattern.edges().front())) {
			roles[at(x)] = role;
		}
	}
	Groups<std::pair<int, IntSet>> alike;
	for (int x = 0; x < n; ++x) {
		alike.add({roles[at(x)], pattern.vertex_labels()[at(x)]}, x);
	}
	std::vector<Permutation> out;
	add_swaps(out, alike.groups(), n);
	return out;
}

std::vector<Permutation> lookup_generators(const Place& place, const Orbit& reached,
                                           const std::vector<Permutation>& generators,
                                           int n, const std::vector<int>& embedding,
                                           const std::vector<OtherStep>& others) {
	const int size = n + static_cast<int>(place.num_new());
	std::vector<Permutation> found = stabilizer(reached, generators, n);
	for (Permutation& a : found) {
		for (int x = n; x < size; ++x) {
			a.push_back(x);
		}
	}
	Groups<std::pair<int, int>> alike;
	for (std::size_t i = 0; i < place.num_new(); ++i) {
		alike.add({place.outside[2 * i], place.outside[2 * i + 1]},
		          n + static_cast<int>(i));
	}
	add_swaps(found, alike.groups(), size);
	std::unordered_map<int, int> where;
	for (std::size_t x = 0; x < embedding.size(); ++x) {
		where.emplace(embedding[x], static_cast<int>(x));
	}
	for (const OtherStep& other : others) {
		if (const Permutation* a = reached.find(other.place)) {
			Permutation b;
			b.reserve(at(size));
			for (int x : *a) {
				b.push_back(where.at(other.vertices[at(x)]));
			}
			for (int v : other.ends) {
				b.push_back(where.at(v));
			}
			found.push_back(std::move(b));
		}
	}
	return reduced(found, size);
}

} // namespace itgm::mining

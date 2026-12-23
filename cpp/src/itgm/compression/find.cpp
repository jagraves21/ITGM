#include "itgm/compression/find.hpp"

#include <algorithm>
#include <map>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>

#include "itgm/compression/detail/matcher.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"

namespace itgm::compression {

namespace detail {

std::size_t Matcher::Hash::operator()(const Key& key) const {
	std::size_t seed = key.directed ? 1 : 0;
	itgm::detail::hash_items(seed, key.minus);
	seed += key.minus.size();
	itgm::detail::hash_items(seed, key.plus);
	return seed;
}

Matcher::Matcher(const Graph& data, const Graph& pattern)
    : data_(data), pattern_(pattern) {
	for (Part part : parts) {
		every_way_ =
		    every_way_ || data.minimal_type().labeling(part) == Labeling::multi;
	}
	std::map<Edge, int> last;
	for (std::size_t k = 0; k < pattern.num_edges(); ++k) {
		const auto [it, inserted] =
		    last.emplace(pattern.edges()[k], static_cast<int>(k));
		twin_.push_back(inserted ? -1 : it->second);
		it->second = static_cast<int>(k);
	}
	at_.reserve(data.num_edges());
	for (std::size_t i = 0; i < data.num_edges(); ++i) {
		const Edge& e = data.edges()[i];
		at_[Key{e.is_directed(), e.minus(), e.plus()}].push_back(static_cast<int>(i));
	}
}

const std::vector<int>* Matcher::at_image(int k, const std::vector<int>& f) const {
	const Edge& h = pattern_.edges()[static_cast<std::size_t>(k)];
	Key key{h.is_directed(), h.minus(), h.plus()};
	for (IntSet* side : {&key.minus, &key.plus}) {
		for (int& x : *side) {
			x = f[static_cast<std::size_t>(x)];
		}
		itgm::detail::make_set(*side);
	}
	const auto it = at_.find(key);
	return it == at_.end() ? nullptr : &it->second;
}

bool Matcher::fits(int edge, int k) const {
	const Edge& h = pattern_.edges()[static_cast<std::size_t>(k)];
	return labels_fit(data_.edges()[static_cast<std::size_t>(edge)].labels(),
	                  h.labels(), data_.minimal_type().labeling(h.part()));
}

bool Matcher::matches(int k, const std::vector<int>& f) const {
	const std::vector<int>* at = at_image(k, f);
	return at && std::any_of(at->begin(), at->end(), [&](int i) { return fits(i, k); });
}

std::vector<int> Matcher::edges(int k, const std::vector<int>& f) const {
	std::vector<int> out;
	if (const std::vector<int>* at = at_image(k, f)) {
		std::copy_if(at->begin(), at->end(), std::back_inserter(out),
		             [&](int i) { return fits(i, k); });
	}
	return out;
}

void Matcher::assignments(
    const std::vector<int>& f,
    const std::function<bool(const std::vector<int>&)>& visit) const {
	const std::size_t m = pattern_.num_edges();
	std::vector<std::vector<int>> options;
	for (std::size_t k = 0; k < m; ++k) {
		options.push_back(edges(static_cast<int>(k), f));
		if (options.back().empty()) {
			return;
		}
	}
	std::vector<int> chosen;
	if (m == 0) {
		visit(chosen);
		return;
	}
	std::vector<std::size_t> next{0}; // the next option to try for each edge
	while (!next.empty()) {
		const std::size_t k = next.size() - 1;
		if (next[k] == options[k].size()) {
			next.pop_back();
			if (!chosen.empty()) {
				chosen.pop_back();
			}
			continue;
		}
		itgm::detail::poll_interrupt();
		const int i = options[k][next[k]++];
		if (std::find(chosen.begin(), chosen.end(), i) != chosen.end()) {
			continue;
		}
		const int twin = every_way_ ? -1 : twin_[k];
		if (twin >= 0 && i < chosen[static_cast<std::size_t>(twin)]) {
			continue;
		}
		chosen.push_back(i);
		if (chosen.size() < m) {
			next.push_back(0);
			continue;
		}
		if (!visit(chosen)) {
			return;
		}
		chosen.pop_back();
	}
}

Instance Matcher::complete(const std::vector<int>& vertices) const {
	if (vertices.size() != static_cast<std::size_t>(pattern_.num_vertices())) {
		throw CompressionError(std::to_string(vertices.size()) +
		                       " vertices are given, but the pattern has " +
		                       std::to_string(pattern_.num_vertices()));
	}
	for (std::size_t k = 0; k < pattern_.num_edges(); ++k) {
		if (!matches(static_cast<int>(k), vertices)) {
			throw CompressionError("no edge of the data matches pattern edge " +
			                       std::to_string(k));
		}
	}
	std::vector<std::vector<int>> choices;
	assignments(vertices, [&](const std::vector<int>& edges) {
		choices.push_back(edges);
		return choices.size() < 2;
	});
	if (choices.empty()) {
		throw CompressionError("the data has too few parallel edges for the pattern");
	}
	if (choices.size() > 1) {
		throw CompressionError("more than one choice of edges fits; list the edges");
	}
	return Instance(vertices, choices.front());
}

} // namespace detail

namespace {

using detail::Matcher;
using itgm::detail::contains;

// The order in which to lay the pattern's vertices, and what to check.
struct Plan {
	// For each pattern vertex, the data vertices with fitting labels and enough
	// edges, sorted.
	std::vector<const std::vector<int>*> fits;
	// For each place in the order: the pattern vertex laid there, the vertices before
	// it that share an edge with it, and the pattern edges whose last vertex it is.
	struct Place {
		int vertex;
		std::vector<int> links;
		std::vector<int> ready;
	};
	std::vector<Place> places;

	explicit Plan(const Matcher& m);

private:
	std::map<std::pair<IntSet, std::size_t>, std::vector<int>> by_need_;
};

Plan::Plan(const Matcher& m) {
	const Graph& data = m.data();
	const Graph& pattern = m.pattern();
	const int p = pattern.num_vertices();
	std::vector<IntSet> ends;
	for (const Edge& e : pattern.edges()) {
		ends.push_back(e.all_vertices());
	}
	std::vector<IntSet> near;
	for (int x = 0; x < p; ++x) {
		IntSet around;
		for (int k : pattern.incident_edges(x)) {
			around = itgm::detail::set_union(around, ends[static_cast<std::size_t>(k)]);
		}
		near.push_back(itgm::detail::set_difference(around, {x}));

		const IntSet& labels = pattern.vertex_labels()[static_cast<std::size_t>(x)];
		const std::size_t degree = pattern.incident_edges(x).size();
		const auto [it, inserted] =
		    by_need_.emplace(std::pair(labels, degree), std::vector<int>());
		if (inserted) {
			for (int v = 0; v < data.num_vertices(); ++v) {
				if (data.incident_edges(v).size() >= degree &&
				    detail::labels_fit(
				        data.vertex_labels()[static_cast<std::size_t>(v)], labels,
				        data.minimal_type().vertex_labeling)) {
					it->second.push_back(v);
				}
			}
		}
		fits.push_back(&it->second);
	}

	const auto size = static_cast<std::size_t>(p);
	std::vector<char> done(size, 0);
	std::vector<int> linked(size, 0);
	while (places.size() < size) {
		// The most links to the vertices laid so far, then the fewest choices.
		std::tuple<int, std::size_t, int, int> best;
		int x = -1;
		for (int y = 0; y < p; ++y) {
			const auto j = static_cast<std::size_t>(y);
			const std::tuple key(-linked[j], fits[j]->size(),
			                     -static_cast<int>(near[j].size()), y);
			if (!done[j] && (x < 0 || key < best)) {
				best = key;
				x = y;
			}
		}
		const auto is_done = [&](int y) {
			return done[static_cast<std::size_t>(y)] != 0;
		};
		done[static_cast<std::size_t>(x)] = 1;
		Place place{x, {}, {}};
		for (int y : near[static_cast<std::size_t>(x)]) {
			if (is_done(y)) {
				place.links.push_back(y);
			}
			++linked[static_cast<std::size_t>(y)];
		}
		for (int k : pattern.incident_edges(x)) {
			const IntSet& at = ends[static_cast<std::size_t>(k)];
			if (std::all_of(at.begin(), at.end(), is_done)) {
				place.ready.push_back(k);
			}
		}
		places.push_back(std::move(place));
	}
}

// Calls visit with every one-to-one map of the pattern's vertices to data vertices
// under which each pattern edge has a matching data edge.
template <typename Visit>
void for_each_mapping(const Matcher& m, Visit visit) {
	const Graph& data = m.data();
	const Plan plan(m);
	const std::size_t p = plan.places.size();
	std::vector<int> f(p, -1);
	std::vector<char> used(static_cast<std::size_t>(data.num_vertices()), 0);
	std::unordered_map<int, std::vector<int>> neighbors;

	const auto near = [&](int v) -> const std::vector<int>& {
		const auto [it, inserted] = neighbors.try_emplace(v);
		if (inserted) {
			for (int e : data.incident_edges(v)) {
				const Edge& edge = data.edges()[static_cast<std::size_t>(e)];
				for (const IntSet* side : {&edge.minus(), &edge.plus()}) {
					it->second.insert(it->second.end(), side->begin(), side->end());
				}
			}
			itgm::detail::make_set(it->second);
		}
		return it->second;
	};

	// For each place: the vertices to try there, and the next one.
	struct Level {
		std::vector<int> own;
		const std::vector<int>* pool = nullptr;
		std::size_t next = 0;
	};
	std::vector<Level> levels(p);
	const auto enter = [&](std::size_t place) {
		const Plan::Place& at = plan.places[place];
		const std::vector<int>& allowed =
		    *plan.fits[static_cast<std::size_t>(at.vertex)];
		Level& level = levels[place];
		level.next = 0;
		if (at.links.empty()) {
			level.pool = &allowed;
			return;
		}
		std::vector<const std::vector<int>*> sets;
		for (int y : at.links) {
			sets.push_back(&near(f[static_cast<std::size_t>(y)]));
		}
		std::sort(sets.begin(), sets.end(),
		          [](const auto* a, const auto* b) { return a->size() < b->size(); });
		level.own.clear();
		for (int v : *sets[0]) {
			if (std::all_of(sets.begin() + 1, sets.end(),
			                [&](const auto* s) { return contains(*s, v); }) &&
			    contains(allowed, v)) {
				level.own.push_back(v);
			}
		}
		level.pool = &level.own;
	};

	std::size_t place = 0;
	enter(0);
	while (true) {
		const Plan::Place& at = plan.places[place];
		Level& level = levels[place];
		int& image = f[static_cast<std::size_t>(at.vertex)];
		if (image >= 0) {
			used[static_cast<std::size_t>(image)] = 0;
			image = -1;
		}
		bool found = false;
		while (!found && level.next < level.pool->size()) {
			itgm::detail::poll_interrupt();
			const int v = (*level.pool)[level.next++];
			if (used[static_cast<std::size_t>(v)]) {
				continue;
			}
			image = v;
			found = std::all_of(at.ready.begin(), at.ready.end(),
			                    [&](int k) { return m.matches(k, f); });
		}
		if (!found) {
			image = -1;
			if (place == 0) {
				return;
			}
			--place;
			continue;
		}
		if (place + 1 == p) {
			visit(f);
			continue;
		}
		used[static_cast<std::size_t>(image)] = 1;
		enter(++place);
	}
}

struct VectorHash {
	std::size_t operator()(const std::vector<int>& items) const {
		std::size_t seed = items.size();
		itgm::detail::hash_items(seed, items);
		return seed;
	}
};

// The vertices and the edges, each sorted, as one key.
std::vector<int> elements(const std::vector<int>& vertices,
                          const std::vector<int>& edges) {
	std::vector<int> key = vertices;
	key.insert(key.end(), edges.begin(), edges.end());
	const auto middle = key.begin() + static_cast<std::ptrdiff_t>(vertices.size());
	std::sort(key.begin(), middle);
	std::sort(middle, key.end());
	return key;
}

} // namespace

std::vector<Instance> find_instances(const Graph& data, const Graph& pattern,
                                     std::optional<std::uint64_t> limit) {
	check_pattern(pattern, data, data.minimal_type());
	const Matcher m(data, pattern);
	std::vector<Instance> found;
	std::unordered_map<std::vector<int>, std::size_t, VectorHash> index;
	for_each_mapping(m, [&](const std::vector<int>& f) {
		m.assignments(f, [&](const std::vector<int>& edges) {
			Instance way(f, edges);
			if (!m.every_way()) {
				const auto it = index.find(elements(f, edges));
				if (it != index.end()) {
					Instance& old = found[it->second];
					if (way < old) {
						old = std::move(way);
					}
					return true;
				}
			}
			if (limit && found.size() == *limit) {
				throw CompressionError("the pattern has more than " +
				                       std::to_string(*limit) + " instances");
			}
			if (!m.every_way()) {
				index.emplace(elements(f, edges), found.size());
			}
			found.push_back(std::move(way));
			return true;
		});
	});
	std::sort(found.begin(), found.end());
	return found;
}

std::size_t count_distinct(const std::vector<Instance>& instances) {
	std::unordered_set<std::vector<int>, VectorHash> seen;
	for (const Instance& x : instances) {
		seen.insert(elements(x.vertices, x.edges));
	}
	return seen.size();
}

Instance complete_instance(const Graph& data, const Graph& pattern,
                           const std::vector<int>& vertices) {
	return Matcher(data, pattern).complete(vertices);
}

} // namespace itgm::compression

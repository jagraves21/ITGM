#include "itgm/compression/find.hpp"

#include <algorithm>
#include <cstddef>
#include <iterator>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <utility>

#include "itgm/compression/detail/matcher.hpp"
#include "itgm/compression/detail/symmetry.hpp"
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
}

const Matcher::Index& Matcher::index() const {
	if (index_.empty()) {
		index_.reserve(data_.num_edges());
		for (std::size_t i = 0; i < data_.num_edges(); ++i) {
			const Edge& e = data_.edges()[i];
			index_[Key{e.is_directed(), e.minus(), e.plus()}].push_back(
			    static_cast<int>(i));
		}
	}
	return index_;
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
	const auto it = index().find(key);
	return it == index().end() ? nullptr : &it->second;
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

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

// The sorted roles of an edge's vertices, which tell how many ends of each kind it has.
std::vector<int> shape_of(const Ends& ends) {
	std::vector<int> roles;
	for (const auto& end : ends) {
		roles.push_back(end.second);
	}
	std::sort(roles.begin(), roles.end());
	return roles;
}

// The edge that leads to v in a list of vertices and edges sorted by vertex, or -1.
int edge_to(const std::vector<std::pair<int, int>>& near, int v) {
	const auto it = std::lower_bound(near.begin(), near.end(), std::pair(v, 0));
	return it != near.end() && it->first == v ? it->second : -1;
}

// Lays the pattern over the data in every way, or with first_only in the first of the
// ways that use the same vertices and edges.
class Finder {
public:
	Finder(const Matcher& m, bool first_only);

	// Calls visit with the vertices and edges of every way.
	template <typename Visit>
	void ways(Visit visit);

private:
	// What a data edge and its vertex v must be like to play a pattern edge and its
	// vertex x, seen from another vertex of that edge. Links that are equal are
	// numbered once.
	struct Link {
		std::vector<int> shape;
		IntSet labels; // the pattern edge's
		int here;      // the role of the vertex it is seen from
		int there;     // the role of x
		IntSet vertex; // the labels of x

		friend bool operator<(const Link& a, const Link& b) {
			return std::tie(a.shape, a.labels, a.here, a.there, a.vertex) <
			       std::tie(b.shape, b.labels, b.here, b.there, b.vertex);
		}
	};
	// A pattern edge that joins a vertex to another one, y.
	struct Joint {
		int y;
		std::size_t link; // from y
		int edge;
	};
	// A pattern vertex in the order they are laid.
	struct Place {
		int vertex;
		// The edges to the vertices laid before it.
		std::vector<Joint> joints;
		// The edges that touch only this vertex.
		std::vector<int> loops;
		// The edges with more than two vertices whose last one this is.
		std::vector<int> ready;
		// The vertices laid before it that must have a smaller data vertex, and those
		// that must have a larger one.
		std::vector<int> above, below;
	};
	// The data vertices that a link leads to from a data vertex, in order, each with
	// one edge that does.
	using Near = std::vector<std::pair<int, int>>;
	// What a pattern vertex needs of a data vertex. Pattern vertices that need the same
	// share it.
	struct Need {
		std::size_t degree;
		std::vector<int> loops; // edges of one of them
		std::vector<std::pair<std::size_t, std::size_t>> neighbors; // over each link
		std::vector<char> fits; // for each data vertex: 0 if not known, 1 no, 2 yes
	};
	// The vertices to try at a place, and the next one.
	struct Level {
		std::vector<int> pool;
		std::size_t next = 0;
		std::vector<const Near*> near; // for each joint
	};

	void plan(const std::vector<Ends>& ends,
	          const std::vector<std::vector<Joint>>& around, bool first_only);
	const Near& near(std::size_t link, int w);
	bool fits(int x, int v);
	void enter(std::size_t place);
	bool lay(std::size_t place, int v);

	const Matcher& m_;
	std::vector<Link> links_;
	std::vector<std::unordered_map<int, Near>> near_; // for each link
	std::vector<Need> needs_;
	std::vector<std::size_t> need_; // for each pattern vertex
	// The data vertices with fitting labels, in order.
	std::map<IntSet, std::vector<int>> alike_;
	std::vector<Place> places_;

	std::vector<int> f_, g_;
	std::vector<char> used_;
	std::vector<Level> levels_;
};

Finder::Finder(const Matcher& m, bool first_only) : m_(m) {
	const Graph& data = m.data();
	const Graph& pattern = m.pattern();
	const std::size_t p = at(pattern.num_vertices());
	std::vector<Ends> ends;
	for (const Edge& e : pattern.edges()) {
		ends.push_back(edge_ends(e));
	}

	std::map<Link, std::size_t> numbers;
	std::vector<std::vector<Joint>> around(p);
	std::vector<std::map<std::size_t, std::set<int>>> neighbors(p);
	std::vector<std::vector<int>> loops(p);
	for (std::size_t k = 0; k < ends.size(); ++k) {
		if (ends[k].size() == 1) {
			loops[at(ends[k][0].first)].push_back(static_cast<int>(k));
			continue;
		}
		const std::vector<int> shape = shape_of(ends[k]);
		const IntSet& labels = pattern.edges()[k].labels();
		for (const auto& [y, here] : ends[k]) {
			for (const auto& [x, there] : ends[k]) {
				if (x == y) {
					continue;
				}
				const auto [it, fresh] = numbers.try_emplace(
				    Link{shape, labels, here, there, pattern.vertex_labels()[at(x)]},
				    links_.size());
				if (fresh) {
					links_.push_back(it->first);
				}
				around[at(x)].push_back({y, it->second, static_cast<int>(k)});
				neighbors[at(y)][it->second].insert(x);
			}
		}
	}
	near_.resize(links_.size());

	using Key = std::tuple<IntSet, std::size_t, std::vector<Edge>,
	                       std::vector<std::pair<std::size_t, std::size_t>>>;
	std::map<Key, std::size_t> known;
	for (std::size_t x = 0; x < p; ++x) {
		const IntSet& labels = pattern.vertex_labels()[x];
		const auto [it, fresh] = alike_.try_emplace(labels);
		if (fresh) {
			for (int v = 0; v < data.num_vertices(); ++v) {
				if (detail::labels_fit(data.vertex_labels()[at(v)], labels,
				                       data.minimal_type().vertex_labeling)) {
					it->second.push_back(v);
				}
			}
		}
		Need need;
		need.degree = pattern.incident_edges(static_cast<int>(x)).size();
		need.loops = loops[x];
		for (const auto& [link, others] : neighbors[x]) {
			need.neighbors.emplace_back(link, others.size());
		}
		std::vector<Edge> alike_loops; // with the vertex left out
		for (int k : need.loops) {
			const Edge& e = pattern.edges()[at(k)];
			alike_loops.push_back(e.is_directed() ? Edge::directed({0}, {0}, e.labels())
			                                      : Edge::undirected({0}, e.labels()));
		}
		const auto found = known.try_emplace(
		    Key{labels, need.degree, std::move(alike_loops), need.neighbors},
		    needs_.size());
		need_.push_back(found.first->second);
		if (found.second) {
			needs_.push_back(std::move(need));
		}
	}
	plan(ends, around, first_only);

	f_.assign(p, -1);
	g_.assign(pattern.num_edges(), -1);
	used_.assign(at(data.num_vertices()), 0);
	levels_.resize(p);
}

// The order is always a vertex with the most neighbors laid before it, and of those one
// with the fewest data vertices to try.
void Finder::plan(const std::vector<Ends>& ends,
                  const std::vector<std::vector<Joint>>& around, bool first_only) {
	const Graph& pattern = m_.pattern();
	const std::size_t p = at(pattern.num_vertices());
	std::vector<std::vector<int>> above(p), below(p);
	if (first_only) {
		for (const auto& [x, y] : detail::first_way(pattern)) {
			above[at(y)].push_back(x);
			below[at(x)].push_back(y);
		}
	}
	std::vector<int> linked(p, 0);
	const auto key = [&](int x) {
		return std::tuple(-linked[at(x)],
		                  alike_.at(pattern.vertex_labels()[at(x)]).size(),
		                  -static_cast<int>(pattern.incident_edges(x).size()), x);
	};
	std::set<std::tuple<int, std::size_t, int, int>> waiting;
	for (int x = 0; x < pattern.num_vertices(); ++x) {
		waiting.insert(key(x));
	}
	std::vector<char> done(p, 0);
	const auto is_done = [&](int y) { return done[at(y)] != 0; };
	while (!waiting.empty()) {
		const int x = std::get<3>(*waiting.begin());
		waiting.erase(waiting.begin());
		Place place{x, {}, {}, {}, {}, {}};
		std::copy_if(pattern.incident_edges(x).begin(), pattern.incident_edges(x).end(),
		             std::back_inserter(place.loops),
		             [&](int k) { return ends[at(k)].size() == 1; });
		IntSet later;
		for (const Joint& joint : around[at(x)]) {
			if (is_done(joint.y)) {
				place.joints.push_back(joint);
			} else {
				later.push_back(joint.y);
			}
		}
		done[at(x)] = 1;
		IntSet large;
		for (const Joint& joint : place.joints) {
			const Ends& on = ends[at(joint.edge)];
			if (on.size() > 2 &&
			    std::all_of(on.begin(), on.end(),
			                [&](const auto& end) { return is_done(end.first); })) {
				large.push_back(joint.edge);
			}
		}
		itgm::detail::make_set(large);
		place.ready = std::move(large);
		std::copy_if(above[at(x)].begin(), above[at(x)].end(),
		             std::back_inserter(place.above), is_done);
		std::copy_if(below[at(x)].begin(), below[at(x)].end(),
		             std::back_inserter(place.below), is_done);
		places_.push_back(std::move(place));
		itgm::detail::make_set(later);
		for (int y : later) {
			waiting.erase(key(y));
			++linked[at(y)];
			waiting.insert(key(y));
		}
	}
}

const Finder::Near& Finder::near(std::size_t link, int w) {
	const auto [it, fresh] = near_[link].try_emplace(w);
	Near& found = it->second;
	if (!fresh) {
		return found;
	}
	const Graph& data = m_.data();
	const GraphType& type = data.minimal_type();
	const Link& want = links_[link];
	for (int e : data.incident_edges(w)) {
		const Edge& edge = data.edges()[at(e)];
		if (edge.minus().size() + edge.plus().size() < want.shape.size() ||
		    !detail::labels_fit(edge.labels(), want.labels,
		                        type.labeling(edge.part()))) {
			continue;
		}
		const Ends ends = edge_ends(edge);
		if (ends.size() != want.shape.size() || shape_of(ends) != want.shape ||
		    std::find(ends.begin(), ends.end(), std::pair(w, want.here)) ==
		        ends.end()) {
			continue;
		}
		for (const auto& [v, role] : ends) {
			if (role == want.there && v != w &&
			    detail::labels_fit(data.vertex_labels()[at(v)], want.vertex,
			                       type.vertex_labeling)) {
				found.emplace_back(v, e);
			}
		}
	}
	std::sort(found.begin(), found.end());
	found.erase(
	    std::unique(found.begin(), found.end(),
		            [](const auto& a, const auto& b) { return a.first == b.first; }),
	    found.end());
	return found;
}

// Whether data vertex v has enough edges and neighbors for pattern vertex x.
bool Finder::fits(int x, int v) {
	Need& need = needs_[need_[at(x)]];
	if (need.fits.empty()) {
		need.fits.assign(at(m_.data().num_vertices()), 0);
	}
	char& known = need.fits[at(v)];
	if (known == 0) {
		bool all = m_.data().incident_edges(v).size() >= need.degree;
		if (all && !need.loops.empty()) {
			const std::vector<int> here(f_.size(), v);
			all = std::all_of(need.loops.begin(), need.loops.end(),
			                  [&](int k) { return m_.matches(k, here); });
		}
		all = all && std::all_of(need.neighbors.begin(), need.neighbors.end(),
		                         [&](const auto& n) {
			                         return near(n.first, v).size() >= n.second;
		                         });
		known = all ? 2 : 1;
	}
	return known == 2;
}

// Lists the data vertices to try at a place, in order.
void Finder::enter(std::size_t place) {
	const Place& now = places_[place];
	Level& level = levels_[place];
	level.next = 0;
	level.pool.clear();
	level.near.clear();
	int low = -1;
	int high = m_.data().num_vertices();
	for (int y : now.above) {
		low = std::max(low, f_[at(y)]);
	}
	for (int y : now.below) {
		high = std::min(high, f_[at(y)]);
	}
	const auto add = [&](int v) {
		if (low < v && v < high && !used_[at(v)] && fits(now.vertex, v)) {
			level.pool.push_back(v);
		}
	};
	if (now.joints.empty()) {
		for (int v : alike_.at(m_.pattern().vertex_labels()[at(now.vertex)])) {
			itgm::detail::poll_interrupt();
			add(v);
		}
		return;
	}
	const Near* smallest = nullptr;
	for (const Joint& joint : now.joints) {
		level.near.push_back(&near(joint.link, f_[at(joint.y)]));
		if (!smallest || level.near.back()->size() < smallest->size()) {
			smallest = level.near.back();
		}
	}
	for (const auto& item : *smallest) {
		const int v = item.first;
		if (std::all_of(level.near.begin(), level.near.end(), [&](const Near* others) {
			    return others == smallest || edge_to(*others, v) >= 0;
		    })) {
			add(v);
		}
	}
}

// Lays the vertex of a place over v, and its edges if each can only be one. Returns
// whether they fit.
bool Finder::lay(std::size_t place, int v) {
	const Place& now = places_[place];
	f_[at(now.vertex)] = v;
	if (!std::all_of(now.ready.begin(), now.ready.end(),
	                 [&](int k) { return m_.matches(k, f_); })) {
		return false;
	}
	if (!m_.data().minimal_type().multi) {
		const std::vector<const Near*>& near = levels_[place].near;
		for (std::size_t j = 0; j < near.size(); ++j) {
			// For an edge with more vertices, this is replaced below or later.
			g_[at(now.joints[j].edge)] = edge_to(*near[j], v);
		}
		for (int k : now.ready) {
			g_[at(k)] = m_.edges(k, f_).front();
		}
		for (int k : now.loops) {
			g_[at(k)] = m_.edges(k, f_).front();
		}
	}
	return true;
}

template <typename Visit>
void Finder::ways(Visit visit) {
	const bool parallel = m_.data().minimal_type().multi;
	std::size_t place = 0;
	enter(0);
	while (true) {
		const int x = places_[place].vertex;
		Level& level = levels_[place];
		if (f_[at(x)] >= 0) {
			used_[at(f_[at(x)])] = 0;
		}
		if (level.next == level.pool.size()) {
			f_[at(x)] = -1;
			if (place == 0) {
				return;
			}
			--place;
			continue;
		}
		itgm::detail::poll_interrupt();
		const int v = level.pool[level.next++];
		if (!lay(place, v)) {
			continue;
		}
		if (place + 1 < places_.size()) {
			used_[at(v)] = 1;
			enter(++place);
		} else if (parallel) {
			m_.assignments(f_, [&](const std::vector<int>& edges) {
				visit(f_, edges);
				return true;
			});
		} else {
			visit(f_, g_);
		}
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
	// Without room for an instance, the first way ends the search.
	const bool first_only = !m.every_way() && limit != std::uint64_t{0};
	std::vector<Instance> found;
	Finder(m, first_only)
	    .ways([&](const std::vector<int>& vertices, const std::vector<int>& edges) {
		    if (limit && found.size() == *limit) {
			    throw CompressionError("the pattern has more than " +
				                       std::to_string(*limit) + " instances");
		    }
		    found.emplace_back(vertices, edges);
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

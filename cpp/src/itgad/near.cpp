#include "itgad/near.hpp"

#include <algorithm>
#include <array>
#include <functional>
#include <iterator>
#include <map>
#include <numeric>
#include <set>
#include <string>
#include <tuple>
#include <unordered_map>
#include <utility>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/detail/symmetry.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/interrupt.hpp"

#include "itgad/changes.hpp"
#include "itgad/errors.hpp"

namespace itgad {

namespace {

using itgm::Alphabets;
using itgm::Edge;
using itgm::Ends;
using itgm::Graph;
using itgm::GraphType;
using itgm::IntSet;
using itgm::Labeling;
using itgm::Part;

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

// Whether the vertices hang together by the edges.
bool is_connected(const Graph& g) {
	std::vector<int> root(at(g.num_vertices()));
	std::iota(root.begin(), root.end(), 0);
	const auto find = [&](int x) {
		while (root[at(x)] != x) {
			root[at(x)] = root[at(root[at(x)])];
			x = root[at(x)];
		}
		return x;
	};
	int pieces = g.num_vertices();
	for (const Edge& e : g.edges()) {
		const IntSet ends = e.all_vertices();
		for (int y : ends) {
			const int a = find(ends.front()), b = find(y);
			if (a != b) {
				root[at(a)] = b;
				--pieces;
			}
		}
	}
	return pieces == 1;
}

// A canonical graph, to compare graphs by: the labels of its vertices, and for each
// edge whether it is directed, its tail, its head or vertices, and its labels.
using Key = std::pair<std::vector<IntSet>,
                      std::vector<std::tuple<bool, IntSet, IntSet, IntSet>>>;

Key key_of(const Graph& g) {
	const Graph c = itgm::codes::canonical_graph(g);
	Key out{c.vertex_labels(), {}};
	for (const Edge& e : c.edges()) {
		out.second.emplace_back(e.is_directed(), e.minus(), e.plus(), e.labels());
	}
	return out;
}

struct PartOfNorm {
	Graph graph;
	// The norm's number of each vertex.
	std::vector<int> vertices;
};

// The graph of the kept edges and their vertices, with new labels.
PartOfNorm part_of(const Graph& norm, const std::vector<int>& kept,
                   const std::function<IntSet(int)>& vertex_labels,
                   const std::function<IntSet(int)>& edge_labels,
                   const Alphabets& alphabets) {
	std::vector<int> xs;
	for (int k : kept) {
		const IntSet all = norm.edges()[at(k)].all_vertices();
		xs.insert(xs.end(), all.begin(), all.end());
	}
	std::sort(xs.begin(), xs.end());
	xs.erase(std::unique(xs.begin(), xs.end()), xs.end());
	const auto renumber = [&](const IntSet& side) {
		std::vector<int> out;
		for (int x : side) {
			out.push_back(static_cast<int>(std::lower_bound(xs.begin(), xs.end(), x) -
			                               xs.begin()));
		}
		return out;
	};
	std::vector<Edge> edges;
	for (int k : kept) {
		const Edge& h = norm.edges()[at(k)];
		edges.push_back(
		    h.is_directed()
		        ? Edge::directed(renumber(h.tail()), renumber(h.head()), edge_labels(k))
				: Edge::undirected(renumber(h.vertices()), edge_labels(k)));
	}
	std::vector<IntSet> labels;
	for (int x : xs) {
		labels.push_back(vertex_labels(x));
	}
	Graph g(static_cast<int>(xs.size()), std::move(edges), std::move(labels),
	        alphabets);
	return {std::move(g), std::move(xs)};
}

// The sorted roles of an edge's vertices.
std::vector<int> shape_of(const Ends& ends) {
	std::vector<int> out;
	for (const auto& end : ends) {
		out.push_back(end.second);
	}
	std::sort(out.begin(), out.end());
	return out;
}

// How many elements of want are not in have.
int count_lost(const IntSet& have, const IntSet& want) {
	return static_cast<int>(std::count_if(want.begin(), want.end(), [&](int label) {
		return !std::binary_search(have.begin(), have.end(), label);
	}));
}

// Lays a pattern over the data with a number of label changes.
class Search {
public:
	Search(const Graph& data, std::vector<bool> banned)
	    : data_(data), type_(data.minimal_type()), banned_(std::move(banned)),
	      used_(at(data.num_vertices())), used_edges_(data.num_edges()) {
		for (const Edge& e : data.edges()) {
			ends_.push_back(edge_ends(e));
			shapes_.push_back(shape_of(ends_.back()));
		}
		for (const IntSet& labels : data.vertex_labels()) {
			++count_[labels];
		}
	}

	using Visit =
	    std::function<void(const std::vector<int>&, const std::vector<int>&, int)>;

	// Calls visit with the vertices and edges of every way with at most budget label
	// changes, and how many it has.
	void ways(const Graph& pattern, int budget, const Visit& visit) {
		pattern_ = &pattern;
		p_ends_.clear();
		p_shapes_.clear();
		for (const Edge& e : pattern.edges()) {
			p_ends_.push_back(edge_ends(e));
			p_shapes_.push_back(shape_of(p_ends_.back()));
		}
		plan();
		f_.assign(at(pattern.num_vertices()), -1);
		g_.assign(pattern.num_edges(), -1);
		budget_ = budget;
		visit_ = &visit;
		lay(0, budget);
	}

private:
	// One step of laying a pattern: a vertex, or an edge between laid vertices.
	struct Step {
		bool is_edge;
		int item;
		// For a vertex, the (edge, vertex laid before) that lead to it.
		std::vector<std::pair<int, int>> links;
		// For a vertex, those laid before it that must have a smaller data vertex. For
		// an edge, the one before it with the same ends and labels, if any.
		std::vector<int> above;
		// For a vertex, those that must have a larger one.
		std::vector<int> below;
	};
	// A data vertex or edge to try, and how many labels have to change.
	using Option = std::pair<int, int>;

	int differ(const IntSet& have, const IntSet& want, Part part) const {
		if (type_.labeling(part) == Labeling::multi) {
			return count_lost(have, want);
		}
		return want != have ? 1 : 0;
	}

	// The order: always a vertex with the most edges to those laid before it, and of
	// those one with the rarest label; and each edge once all its vertices are.
	void plan() {
		const Graph& pattern = *pattern_;
		const int p = pattern.num_vertices();
		const auto pairs = itgm::compression::detail::first_way(pattern);
		std::vector<bool> done(at(p)), settled(pattern.num_edges());
		steps_.clear();
		const auto key = [&](int x) {
			const auto& near = pattern.incident_edges(x);
			const auto linked = std::count_if(near.begin(), near.end(), [&](int k) {
				const Ends& ends = p_ends_[at(k)];
				return std::any_of(ends.begin(), ends.end(), [&](const auto& end) {
					return done[at(end.first)];
				});
			});
			const auto alike = count_.find(pattern.vertex_labels()[at(x)]);
			return std::make_tuple(-static_cast<long>(linked),
			                       alike == count_.end() ? 0 : alike->second,
			                       -static_cast<long>(near.size()), x);
		};
		for (int laid = 0; laid < p; ++laid) {
			int x = -1;
			for (int y = 0; y < p; ++y) {
				if (!done[at(y)] && (x < 0 || key(y) < key(x))) {
					x = y;
				}
			}
			Step step{false, x, {}, {}, {}};
			for (int k : pattern.incident_edges(x)) {
				for (const auto& end : p_ends_[at(k)]) {
					if (done[at(end.first)]) {
						step.links.emplace_back(k, end.first);
					}
				}
			}
			for (const auto& [a, b] : pairs) {
				if (b == x && done[at(a)]) {
					step.above.push_back(a);
				}
				if (a == x && done[at(b)]) {
					step.below.push_back(b);
				}
			}
			steps_.push_back(std::move(step));
			done[at(x)] = true;
			for (int k : pattern.incident_edges(x)) {
				const Ends& ends = p_ends_[at(k)];
				if (settled[at(k)] ||
				    !std::all_of(ends.begin(), ends.end(), [&](const auto& end) {
					    return done[at(end.first)];
				    })) {
					continue;
				}
				Step edge{true, k, {}, {}, {}};
				const Edge& h = pattern.edges()[at(k)];
				for (int j = static_cast<int>(pattern.num_edges()) - 1; j >= 0; --j) {
					const Edge& other = pattern.edges()[at(j)];
					if (settled[at(j)] && p_ends_[at(j)] == ends &&
					    other.part() == h.part() && other.labels() == h.labels()) {
						edge.above.push_back(j);
						break;
					}
				}
				steps_.push_back(std::move(edge));
				settled[at(k)] = true;
			}
		}
	}

	std::vector<Option> vertices(const Step& step, int left) const {
		const Graph& pattern = *pattern_;
		const IntSet& want = pattern.vertex_labels()[at(step.item)];
		const std::size_t degree = pattern.incident_edges(step.item).size();
		int low = -1, high = data_.num_vertices();
		for (int y : step.above) {
			low = std::max(low, f_[at(y)]);
		}
		for (int y : step.below) {
			high = std::min(high, f_[at(y)]);
		}
		std::vector<Option> out;
		const auto consider = [&](int v) {
			if (v <= low || v >= high || used_[at(v)] || banned_[at(v)] ||
			    data_.incident_edges(v).size() < degree) {
				return;
			}
			const int cost = differ(data_.vertex_labels()[at(v)], want, Part::vertex);
			if (cost <= left) {
				out.emplace_back(v, cost);
			}
		};
		if (step.links.empty()) {
			for (int v = low + 1; v < high; ++v) {
				consider(v);
			}
			return out;
		}
		const auto& [k, y] = *std::min_element(
		    step.links.begin(), step.links.end(), [&](const auto& a, const auto& b) {
			    return data_.incident_edges(f_[at(a.second)]).size() <
				       data_.incident_edges(f_[at(b.second)]).size();
		    });
		const Edge& h = pattern.edges()[at(k)];
		const Ends& ends = p_ends_[at(k)];
		const auto role = [&](int x) {
			return std::find_if(ends.begin(), ends.end(),
			                    [&](const auto& end) { return end.first == x; })
			    ->second;
		};
		const std::pair<int, int> here{f_[at(y)], role(y)};
		const int there = role(step.item);
		for (int e : data_.incident_edges(here.first)) {
			const Edge& edge = data_.edges()[at(e)];
			const Ends& its = ends_[at(e)];
			if (edge.part() != h.part() || shapes_[at(e)] != p_shapes_[at(k)] ||
			    std::find(its.begin(), its.end(), here) == its.end() ||
			    differ(edge.labels(), h.labels(), h.part()) > left) {
				continue;
			}
			for (const auto& [v, r] : its) {
				if (r == there) {
					consider(v);
				}
			}
		}
		std::sort(out.begin(), out.end());
		out.erase(std::unique(out.begin(), out.end()), out.end());
		return out;
	}

	std::vector<Option> edges(const Step& step, int left) const {
		const Edge& h = pattern_->edges()[at(step.item)];
		Ends want;
		for (const auto& [x, role] : p_ends_[at(step.item)]) {
			want.emplace_back(f_[at(x)], role);
		}
		std::sort(want.begin(), want.end());
		const int low = step.above.empty() ? -1 : g_[at(step.above.front())];
		const std::vector<int>* fewest = nullptr;
		for (const auto& end : want) {
			const auto& near = data_.incident_edges(end.first);
			if (fewest == nullptr || near.size() < fewest->size()) {
				fewest = &near;
			}
		}
		std::vector<Option> out;
		for (int e : *fewest) {
			const Edge& edge = data_.edges()[at(e)];
			if (e <= low || used_edges_[at(e)] || edge.part() != h.part() ||
			    ends_[at(e)] != want) {
				continue;
			}
			const int cost = differ(edge.labels(), h.labels(), h.part());
			if (cost <= left) {
				out.emplace_back(e, cost);
			}
		}
		return out;
	}

	// Takes step i and those after it in every way.
	void lay(std::size_t i, int left) {
		if (i == steps_.size()) {
			(*visit_)(f_, g_, budget_ - left);
			return;
		}
		itgm::detail::poll_interrupt();
		const Step& step = steps_[i];
		int& slot = step.is_edge ? g_[at(step.item)] : f_[at(step.item)];
		std::vector<bool>& used = step.is_edge ? used_edges_ : used_;
		for (const auto& [value, cost] :
		     step.is_edge ? edges(step, left) : vertices(step, left)) {
			slot = value;
			used[at(value)] = true;
			lay(i + 1, left - cost);
			used[at(value)] = false;
		}
		slot = -1;
	}

	const Graph& data_;
	const GraphType& type_;
	// The data vertices that may not be used.
	std::vector<bool> banned_;
	std::vector<bool> used_, used_edges_;
	std::vector<Ends> ends_;
	std::vector<std::vector<int>> shapes_;
	std::map<IntSet, long> count_;

	const Graph* pattern_ = nullptr;
	std::vector<Ends> p_ends_;
	std::vector<std::vector<int>> p_shapes_;
	std::vector<Step> steps_;
	std::vector<int> f_, g_;
	int budget_ = 0;
	const Visit* visit_ = nullptr;
};

// What the changes of a near match say about it, whichever way they lie.
struct Description {
	// Changed vertex, undirected and directed labels, missing vertices, and labels that
	// are left. With the numbers of changes and of missing edges, they give every cost
	// and length.
	std::array<int, 5> kinds;
	// What is there, in canonical form. It does not depend on how the data is numbered.
	Key key;
};

// One way to explain a place. The smallest of a place is kept.
struct Reading {
	// How many changes, with the missing vertices.
	std::size_t count = 0;
	// How many missing edges: a wrong label explains more than a missing edge.
	int gone = 0;
	const Description* what = nullptr;
	std::vector<int> vertices, edges;

	friend bool operator<(const Reading& a, const Reading& b) {
		const auto numbers = [](const Reading& r) {
			return std::tie(r.count, r.gone, r.what->kinds);
		};
		if (numbers(a) != numbers(b)) {
			return numbers(a) < numbers(b);
		}
		if (a.what != b.what && a.what->key != b.what->key) {
			return a.what->key < b.what->key;
		}
		return std::tie(a.vertices, a.edges) < std::tie(b.vertices, b.edges);
	}
};

// Works out the readings of near matches.
class Reader {
public:
	Reader(const Graph& data, const Graph& norm)
	    : data_(data), norm_(norm), type_(data.minimal_type()),
	      alphabets_(data.alphabets().vertex() + 1, data.alphabets().undirected() + 1,
		             data.alphabets().directed() + 1) {}

	Reading read(std::vector<int> vertices, std::vector<int> edges) {
		std::vector<Change> changes = changes_of(data_, norm_, type_, vertices, edges);
		const std::size_t count = changes.size();
		auto known = known_.find(changes);
		if (known == known_.end()) {
			known = known_.emplace(std::move(changes), describe(vertices, edges)).first;
		}
		const auto gone = std::count(edges.begin(), edges.end(), -1);
		return {count, static_cast<int>(gone), &known->second, std::move(vertices),
		        std::move(edges)};
	}

private:
	// The labels that are there. One beyond the alphabet marks what has lost them all.
	IntSet there(const IntSet& have, const IntSet& want, Part part) const {
		if (type_.labeling(part) != Labeling::multi) {
			return have;
		}
		IntSet out;
		std::set_intersection(have.begin(), have.end(), want.begin(), want.end(),
		                      std::back_inserter(out));
		if (out.empty()) {
			out.push_back(data_.alphabets().size(part));
		}
		return out;
	}

	Description describe(const std::vector<int>& vertices,
	                     const std::vector<int>& edges) const {
		const auto edge_labels = [&](int k) {
			const Edge& h = norm_.edges()[at(k)];
			return there(data_.edges()[at(edges[at(k)])].labels(), h.labels(),
			             h.part());
		};
		const auto vertex_labels = [&](int x) {
			return there(data_.vertex_labels()[at(vertices[at(x)])],
			             norm_.vertex_labels()[at(x)], Part::vertex);
		};
		std::vector<int> kept;
		for (std::size_t k = 0; k < edges.size(); ++k) {
			if (edges[k] >= 0) {
				kept.push_back(static_cast<int>(k));
			}
		}
		const PartOfNorm part =
		    part_of(norm_, kept, vertex_labels, edge_labels, alphabets_);
		Description out{{}, key_of(part.graph)};
		for (int x : part.vertices) {
			const IntSet& want = norm_.vertex_labels()[at(x)];
			out.kinds[4] += static_cast<int>(want.size());
			out.kinds[at(static_cast<int>(Part::vertex))] +=
			    count_lost(vertex_labels(x), want);
		}
		for (int k : kept) {
			const Edge& h = norm_.edges()[at(k)];
			out.kinds[4] += static_cast<int>(h.labels().size());
			out.kinds[at(static_cast<int>(h.part()))] +=
			    count_lost(edge_labels(k), h.labels());
		}
		out.kinds[3] = norm_.num_vertices() - static_cast<int>(part.vertices.size());
		return out;
	}

	const Graph& data_;
	const Graph& norm_;
	const GraphType& type_;
	Alphabets alphabets_;
	// References to the descriptions stay valid as more are added.
	std::map<std::vector<Change>, Description> known_;
};

struct Hash {
	std::size_t operator()(const IntSet& set) const {
		std::size_t h = set.size();
		for (int v : set) {
			h = h * 1'000'003U + static_cast<std::size_t>(v);
		}
		return h;
	}
};

// The best reading of every set of vertices that has a near match.
using Best = std::unordered_map<IntSet, Reading, Hash>;

// Calls visit with every choice of size of the numbers below n, in order.
void combinations(int n, int size, const std::function<void(const IntSet&)>& visit) {
	IntSet chosen(at(size));
	std::iota(chosen.begin(), chosen.end(), 0);
	while (true) {
		visit(chosen);
		int i = size - 1;
		while (i >= 0 && chosen[at(i)] == n - size + i) {
			--i;
		}
		if (i < 0) {
			return;
		}
		++chosen[at(i)];
		for (int j = i + 1; j < size; ++j) {
			chosen[at(j)] = chosen[at(j - 1)] + 1;
		}
	}
}

Best candidates(const Graph& data, const Graph& norm, int max_changes,
                const std::vector<bool>& banned, Reader& reader,
                std::optional<std::uint64_t> limit) {
	Search search(data, banned);
	Best best;
	std::set<Key> seen;
	const int q = static_cast<int>(norm.num_edges());
	for (int gone = 0; gone <= std::min(max_changes, q - 1); ++gone) {
		combinations(q, gone, [&](const IntSet& missing) {
			itgm::detail::poll_interrupt();
			std::vector<int> kept;
			for (int k = 0; k < q; ++k) {
				if (!std::binary_search(missing.begin(), missing.end(), k)) {
					kept.push_back(k);
				}
			}
			const PartOfNorm part = part_of(
			    norm, kept, [&](int x) { return norm.vertex_labels()[at(x)]; },
			    [&](int k) { return norm.edges()[at(k)].labels(); }, data.alphabets());
			// Sets of edges that leave isomorphic graphs give the same near matches.
			if (!is_connected(part.graph) || !seen.insert(key_of(part.graph)).second) {
				return;
			}
			search.ways(
			    part.graph, max_changes - gone,
			    [&](const std::vector<int>& f, const std::vector<int>& g, int cost) {
				    if (gone + cost == 0) {
					    return; // an exact instance
				    }
				    std::vector<int> vertices(at(norm.num_vertices()), -1);
				    std::vector<int> edges(at(q), -1);
				    for (std::size_t i = 0; i < f.size(); ++i) {
					    vertices[at(part.vertices[i])] = f[i];
				    }
				    for (std::size_t i = 0; i < g.size(); ++i) {
					    edges[at(kept[i])] = g[i];
				    }
				    IntSet place = f;
				    std::sort(place.begin(), place.end());
				    Reading reading =
				        reader.read(std::move(vertices), std::move(edges));
				    const auto old = best.find(place);
				    if (old != best.end()) {
					    if (reading < old->second) {
						    old->second = std::move(reading);
					    }
					    return;
				    }
				    if (limit && best.size() >= *limit) {
					    throw AnomalyError("the norm has more than " +
						                   std::to_string(*limit) + " near matches");
				    }
				    best.emplace(std::move(place), std::move(reading));
			    });
		});
	}
	return best;
}

// Keeps one near match where one lies within another: the one with the fewest changes,
// or the larger one if they have as many. Exact instances have none. They are gone
// through from the fewest changes to the most and from large to small, and one is kept
// unless it contains, or is contained in, one that was kept before.
std::vector<Reading> choose(const std::vector<IntSet>& instances, Best best) {
	struct Item {
		std::size_t count;
		const IntSet* place;
		Reading* reading;
	};
	std::vector<Item> order;
	for (const IntSet& s : instances) {
		order.push_back({0, &s, nullptr});
	}
	for (auto& [place, reading] : best) {
		order.push_back({reading.count, &place, &reading});
	}
	std::sort(order.begin(), order.end(), [](const Item& a, const Item& b) {
		return a.count != b.count ? a.count < b.count
		                          : a.place->size() > b.place->size();
	});
	std::unordered_map<int, std::size_t> common;
	for (const Item& item : order) {
		for (int v : *item.place) {
			++common[v];
		}
	}
	using Sets = std::unordered_map<int, std::vector<const IntSet*>>;
	Sets through; // the kept sets by each of their vertices
	Sets led;     // the kept sets by their rarest vertex
	const auto any = [](const Sets& sets, int v, const auto& test) {
		const auto found = sets.find(v);
		return found != sets.end() &&
		       std::any_of(found->second.begin(), found->second.end(), test);
	};
	const auto within = [](const IntSet& a, const IntSet& b) {
		return std::includes(b.begin(), b.end(), a.begin(), a.end());
	};
	std::vector<Reading> out;
	for (const Item& item : order) {
		itgm::detail::poll_interrupt();
		const IntSet& s = *item.place;
		const int rarest = *std::min_element(s.begin(), s.end(), [&](int a, int b) {
			return std::make_pair(common[a], a) < std::make_pair(common[b], b);
		});
		if (any(through, rarest, [&](const IntSet* t) { return within(s, *t); }) ||
		    std::any_of(s.begin(), s.end(), [&](int v) {
			    return any(led, v, [&](const IntSet* t) { return within(*t, s); });
		    })) {
			continue;
		}
		for (int v : s) {
			through[v].push_back(&s);
		}
		led[rarest].push_back(&s);
		if (item.reading != nullptr) {
			out.push_back(std::move(*item.reading));
		}
	}
	return out;
}

} // namespace

NearMatches near_matches(const Graph& data, const Graph& norm, int max_changes,
                         bool overlap, std::optional<std::uint64_t> limit) {
	itgm::compression::check_pattern(norm, data, data.minimal_type());
	if (norm.num_edges() == 0) {
		throw AnomalyError("the norm must have an edge");
	}
	if (!is_connected(norm)) {
		throw AnomalyError("the norm must be connected");
	}
	if (max_changes < 1) {
		throw AnomalyError("max_changes must be an int >= 1, got " +
		                   std::to_string(max_changes));
	}
	std::set<IntSet> places;
	std::vector<bool> covered(at(data.num_vertices()));
	for (auto& x : itgm::compression::find_instances(data, norm, limit)) {
		std::sort(x.vertices.begin(), x.vertices.end());
		for (int v : x.vertices) {
			covered[at(v)] = true;
		}
		places.insert(std::move(x.vertices));
	}
	NearMatches out;
	out.num_instances = places.size();
	out.num_covered =
	    static_cast<std::size_t>(std::count(covered.begin(), covered.end(), true));
	std::vector<IntSet> instances;
	if (overlap) {
		instances.assign(places.begin(), places.end());
		covered.assign(covered.size(), false);
	}
	Reader reader(data, norm);
	std::vector<Reading> chosen =
	    choose(instances, candidates(data, norm, max_changes, covered, reader, limit));
	std::sort(chosen.begin(), chosen.end(), [](const Reading& a, const Reading& b) {
		return std::tie(a.vertices, a.edges) < std::tie(b.vertices, b.edges);
	});
	std::map<Key, int> groups;
	for (Reading& r : chosen) {
		const int next = static_cast<int>(groups.size());
		const int group = groups.emplace(r.what->key, next).first->second;
		out.matches.push_back({std::move(r.vertices), std::move(r.edges), group});
	}
	return out;
}

} // namespace itgad

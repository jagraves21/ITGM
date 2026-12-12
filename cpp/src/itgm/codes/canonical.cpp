#include "itgm/codes/canonical.hpp"

#include <algorithm>
#include <cstdint>
#include <map>
#include <numeric>
#include <optional>
#include <set>
#include <tuple>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::codes {

const char* canonical_form_name(CanonicalForm form) {
	return form == CanonicalForm::refined ? "refined" : "lexmin";
}

CanonicalForm canonical_form_from_name(const std::string& name) {
	for (CanonicalForm f : canonical_forms) {
		if (name == canonical_form_name(f)) {
			return f;
		}
	}
	throw CodeError("unknown canonical form " + detail::py_repr(name) +
	                "; expected one of ('refined', 'lexmin')");
}

namespace {

// Cell symbols, in the lexmin order.
constexpr int MINUS = 0;
constexpr int ZERO = 1;
constexpr int PLUS = 2;
constexpr int BOTH = 3;

// A label set's sort key: its size, then its sorted labels.
using LabelKey = std::pair<std::size_t, std::vector<int>>;

LabelKey label_key(const IntSet& labels) {
	return {labels.size(), labels};
}

using Cells = std::vector<std::pair<int, int>>; // (edge, symbol), sorted by edge

// For each vertex, its non-zero cells by edge index.
std::vector<Cells> cells_of(const Graph& g) {
	std::vector<Cells> rows(static_cast<std::size_t>(g.num_vertices()));
	const auto& edges = g.edges();
	for (std::size_t e = 0; e < edges.size(); ++e) {
		const Edge& edge = edges[e];
		const int ei = static_cast<int>(e);
		if (!edge.is_directed()) {
			for (int v : edge.vertices()) {
				rows[static_cast<std::size_t>(v)].emplace_back(ei, PLUS);
			}
			continue;
		}
		for (int v : edge.all_vertices()) {
			const bool in_head =
			    std::binary_search(edge.head().begin(), edge.head().end(), v);
			const bool in_tail =
			    std::binary_search(edge.tail().begin(), edge.tail().end(), v);
			rows[static_cast<std::size_t>(v)].emplace_back(
			    ei, in_head && in_tail ? BOTH : (in_head ? PLUS : MINUS));
		}
	}
	return rows;
}

// Python's _rank: each key's index among the sorted distinct keys.
template <typename K>
std::vector<int> rank_keys(const std::vector<K>& keys) {
	std::vector<std::size_t> idx(keys.size());
	std::iota(idx.begin(), idx.end(), 0);
	std::sort(idx.begin(), idx.end(),
	          [&](std::size_t a, std::size_t b) { return keys[a] < keys[b]; });
	std::vector<int> out(keys.size());
	int r = -1;
	for (std::size_t i = 0; i < idx.size(); ++i) {
		if (i == 0 || keys[idx[i - 1]] < keys[idx[i]]) {
			++r;
		}
		out[idx[i]] = r;
	}
	return out;
}

int count_distinct(std::vector<int> colors) {
	std::sort(colors.begin(), colors.end());
	return static_cast<int>(std::unique(colors.begin(), colors.end()) - colors.begin());
}

// -- refined ----------------------------------------------------------------------

using Adj = std::vector<std::pair<int, int>>; // (node, symbol), sorted
using Column = std::pair<int, std::vector<std::pair<int, int>>>;
using Cert =
    std::tuple<std::vector<Column>, std::vector<LabelKey>, std::vector<LabelKey>>;

class Refined {
public:
	explicit Refined(const Graph& g) : g_(g), n_(g.num_vertices()) {
		const auto rows = cells_of(g);
		const std::size_t num_edges = g.edges().size();
		adj_.resize(static_cast<std::size_t>(n_) + num_edges);
		for (int v = 0; v < n_; ++v) {
			for (auto [e, rel] : rows[static_cast<std::size_t>(v)]) {
				adj_[static_cast<std::size_t>(v)].emplace_back(n_ + e, rel);
				adj_[static_cast<std::size_t>(n_ + e)].emplace_back(v, rel);
			}
		}
		for (auto& a : adj_) {
			std::sort(a.begin(), a.end());
		}
		for (const auto& s : g.vertex_labels()) {
			vkey_.push_back(label_key(s));
		}
		for (const auto& e : g.edges()) {
			kind_.push_back(e.is_directed() ? 1 : 0);
			ekey_.push_back(label_key(e.labels()));
		}
		std::vector<std::pair<int, LabelKey>> keys;
		for (const auto& k : vkey_) {
			keys.emplace_back(0, k);
		}
		for (std::size_t e = 0; e < num_edges; ++e) {
			keys.emplace_back(1 + kind_[e], ekey_[e]);
		}
		root_ = refine(rank_keys(keys));
	}

	void run() {
		search(root_, {});
	}

	const Cert& cert() const {
		return best_->cert;
	}
	Order order() const {
		return {best_->vorder, best_->eorder};
	}

private:
	struct Best {
		Cert cert;
		std::vector<int> vorder;
		std::vector<int> eorder;
	};

	// Color refinement: a node's new color ranks its old color and the sorted
	// (symbol, color) pairs of its neighbors, until the number of colors stops
	// growing. The signatures live in one flat buffer, one 64-bit key per pair.
	std::vector<int> refine(std::vector<int> colors) const {
		const std::size_t size = colors.size();
		std::vector<std::uint64_t> buf;
		std::vector<std::size_t> start(size + 1);
		std::vector<std::size_t> idx(size);
		int count = count_distinct(colors);
		while (true) {
			buf.clear();
			for (std::size_t x = 0; x < size; ++x) {
				start[x] = buf.size();
				for (auto [y, rel] : adj_[x]) {
					buf.push_back((static_cast<std::uint64_t>(rel) << 32) |
					              static_cast<std::uint32_t>(
					                  colors[static_cast<std::size_t>(y)]));
				}
				std::sort(buf.begin() + static_cast<std::ptrdiff_t>(start[x]),
				          buf.end());
			}
			start[size] = buf.size();
			auto less = [&](std::size_t a, std::size_t b) {
				if (colors[a] != colors[b]) {
					return colors[a] < colors[b];
				}
				return std::lexicographical_compare(
				    buf.begin() + static_cast<std::ptrdiff_t>(start[a]),
				    buf.begin() + static_cast<std::ptrdiff_t>(start[a + 1]),
				    buf.begin() + static_cast<std::ptrdiff_t>(start[b]),
				    buf.begin() + static_cast<std::ptrdiff_t>(start[b + 1]));
			};
			std::iota(idx.begin(), idx.end(), 0);
			std::sort(idx.begin(), idx.end(), less);
			std::vector<int> next(size);
			int r = -1;
			for (std::size_t i = 0; i < size; ++i) {
				if (i == 0 || less(idx[i - 1], idx[i])) {
					++r;
				}
				next[idx[i]] = r;
			}
			colors = std::move(next);
			const int new_count = r + 1;
			if (new_count == count) {
				return colors;
			}
			count = new_count;
		}
	}

	void leaf(const std::vector<int>& colors) {
		std::vector<int> vorder(static_cast<std::size_t>(n_));
		std::iota(vorder.begin(), vorder.end(), 0);
		std::stable_sort(vorder.begin(), vorder.end(), [&](int a, int b) {
			return colors[static_cast<std::size_t>(a)] <
			       colors[static_cast<std::size_t>(b)];
		});
		std::vector<int> row(static_cast<std::size_t>(n_));
		for (std::size_t i = 0; i < vorder.size(); ++i) {
			row[static_cast<std::size_t>(vorder[i])] = static_cast<int>(i);
		}
		const std::size_t num_edges = g_.edges().size();
		std::vector<std::vector<std::pair<int, int>>> col(num_edges);
		for (std::size_t e = 0; e < num_edges; ++e) {
			for (auto [v, rel] : adj_[static_cast<std::size_t>(n_) + e]) {
				col[e].emplace_back(row[static_cast<std::size_t>(v)], rel);
			}
			std::sort(col[e].begin(), col[e].end());
		}
		std::vector<int> cols(num_edges);
		std::iota(cols.begin(), cols.end(), 0);
		std::sort(cols.begin(), cols.end(), [&](int a, int b) {
			const auto ua = static_cast<std::size_t>(a);
			const auto ub = static_cast<std::size_t>(b);
			return std::tie(kind_[ua], col[ua], ekey_[ua], a) <
			       std::tie(kind_[ub], col[ub], ekey_[ub], b);
		});
		Cert cert;
		auto& [columns, vkeys, ekeys] = cert;
		for (int e : cols) {
			const auto ue = static_cast<std::size_t>(e);
			columns.emplace_back(kind_[ue], col[ue]);
			ekeys.push_back(ekey_[ue]);
		}
		for (int v : vorder) {
			vkeys.push_back(vkey_[static_cast<std::size_t>(v)]);
		}
		if (!best_ || cert < best_->cert) {
			best_ = Best{std::move(cert), std::move(vorder), std::move(cols)};
		} else if (cert == best_->cert) {
			// vorder[i] -> best[i] is an automorphism.
			std::vector<int> perm(static_cast<std::size_t>(n_));
			for (std::size_t i = 0; i < vorder.size(); ++i) {
				perm[static_cast<std::size_t>(vorder[i])] = best_->vorder[i];
			}
			automorphisms_.push_back(std::move(perm));
		}
	}

	// Union-find roots of the orbits of the automorphisms that fix every vertex
	// of fixed.
	std::vector<int> orbit_roots(const std::vector<int>& fixed) const {
		std::vector<int> parent(static_cast<std::size_t>(n_));
		std::iota(parent.begin(), parent.end(), 0);
		auto find = [&](int x) {
			while (parent[static_cast<std::size_t>(x)] != x) {
				auto& p = parent[static_cast<std::size_t>(x)];
				p = parent[static_cast<std::size_t>(p)];
				x = p;
			}
			return x;
		};
		for (const auto& perm : automorphisms_) {
			bool fixes = std::all_of(fixed.begin(), fixed.end(), [&](int v) {
				return perm[static_cast<std::size_t>(v)] == v;
			});
			if (!fixes) {
				continue;
			}
			for (int v = 0; v < n_; ++v) {
				const int a = find(v);
				const int b = find(perm[static_cast<std::size_t>(v)]);
				if (a != b) {
					parent[static_cast<std::size_t>(a)] = b;
				}
			}
		}
		std::vector<int> roots(static_cast<std::size_t>(n_));
		for (int v = 0; v < n_; ++v) {
			roots[static_cast<std::size_t>(v)] = find(v);
		}
		return roots;
	}

	void search(const std::vector<int>& colors, const std::vector<int>& prefix) {
		// The first vertex color class (by color) with more than one vertex.
		std::vector<int> size(colors.size());
		for (int v = 0; v < n_; ++v) {
			++size[static_cast<std::size_t>(colors[static_cast<std::size_t>(v)])];
		}
		std::vector<int> members;
		const std::vector<int>* target = nullptr;
		for (std::size_t c = 0; c < size.size(); ++c) {
			if (size[c] > 1) {
				for (int v = 0; v < n_; ++v) {
					if (colors[static_cast<std::size_t>(v)] == static_cast<int>(c)) {
						members.push_back(v);
					}
				}
				target = &members;
				break;
			}
		}
		if (!target) {
			leaf(colors);
			return;
		}
		std::vector<int> explored;
		std::set<Adj> twins;
		for (int w : *target) {
			const Adj& aw = adj_[static_cast<std::size_t>(w)];
			if (twins.count(aw)) {
				continue;
			}
			if (!explored.empty()) {
				const auto roots = orbit_roots(prefix);
				const int rw = roots[static_cast<std::size_t>(w)];
				bool seen = std::any_of(explored.begin(), explored.end(), [&](int v) {
					return roots[static_cast<std::size_t>(v)] == rw;
				});
				if (seen) {
					continue;
				}
			}
			std::vector<int> child(colors.size());
			for (std::size_t i = 0; i < colors.size(); ++i) {
				child[i] = 2 * colors[i] + 1;
			}
			child[static_cast<std::size_t>(w)] =
			    2 * colors[static_cast<std::size_t>(w)];
			std::vector<int> next_prefix = prefix;
			next_prefix.push_back(w);
			search(refine(rank_keys(child)), next_prefix);
			explored.push_back(w);
			twins.insert(aw);
		}
	}

	const Graph& g_;
	int n_;
	std::vector<Adj> adj_;
	std::vector<int> kind_;
	std::vector<LabelKey> vkey_;
	std::vector<LabelKey> ekey_;
	std::vector<int> root_;
	std::optional<Best> best_;
	std::vector<std::vector<int>> automorphisms_;
};

} // namespace

Order refined_order(const Graph& g) {
	Refined r(g);
	r.run();
	return r.order();
}

// -- lexmin -----------------------------------------------------------------------

Order lexmin_order(const Graph& g) {
	const int n = g.num_vertices();
	const auto& edges = g.edges();
	const std::size_t num_edges = edges.size();
	const auto rows = cells_of(g);
	// Dense cells: lexmin is for small graphs only.
	std::vector<std::vector<int>> cell(static_cast<std::size_t>(n),
	                                   std::vector<int>(num_edges, ZERO));
	for (int v = 0; v < n; ++v) {
		for (auto [e, rel] : rows[static_cast<std::size_t>(v)]) {
			cell[static_cast<std::size_t>(v)][static_cast<std::size_t>(e)] = rel;
		}
	}
	std::vector<LabelKey> vkey;
	for (const auto& s : g.vertex_labels()) {
		vkey.push_back(label_key(s));
	}
	std::vector<LabelKey> ekey;
	for (const auto& e : edges) {
		ekey.push_back(label_key(e.labels()));
	}
	// Twin vertices (identical rows) are interchangeable.
	const std::vector<Cells>& twin_class = rows;

	using Groups = std::vector<std::vector<int>>;
	struct State {
		std::vector<int> prefix;
		std::vector<int> remaining; // sorted
		Groups groups;
	};
	auto vkeys_of = [&](const std::vector<int>& vs) {
		std::vector<LabelKey> out;
		for (int v : vs) {
			out.push_back(vkey[static_cast<std::size_t>(v)]);
		}
		return out;
	};

	Groups groups0;
	if (!g.undirected_edges().empty()) {
		groups0.push_back(g.undirected_edges());
	}
	if (!g.directed_edges().empty()) {
		groups0.push_back(g.directed_edges());
	}
	std::vector<int> all(static_cast<std::size_t>(n));
	std::iota(all.begin(), all.end(), 0);
	std::vector<State> states{State{{}, all, groups0}};

	using Sig = std::pair<std::vector<int>, Groups>; // groups as sorted sets
	for (int step = 0; step < n; ++step) {
		std::optional<std::vector<int>> best_row;
		std::vector<State> next;
		std::map<Sig, std::size_t> index;
		for (const State& st : states) {
			// One representative per twin class among the remaining vertices.
			std::vector<std::pair<const Cells*, int>> reps;
			for (int v : st.remaining) {
				const Cells& c = twin_class[static_cast<std::size_t>(v)];
				auto it = std::find_if(reps.begin(), reps.end(),
				                       [&](const auto& r) { return *r.first == c; });
				if (it == reps.end()) {
					reps.emplace_back(&c, v);
				} else {
					const int w = it->second;
					if (std::tie(vkey[static_cast<std::size_t>(v)], v) <
					    std::tie(vkey[static_cast<std::size_t>(w)], w)) {
						it->second = v;
					}
				}
			}
			for (const auto& [cls, v] : reps) {
				const auto& row_v = cell[static_cast<std::size_t>(v)];
				std::vector<int> row;
				row.reserve(num_edges);
				Groups new_groups;
				for (const auto& grp : st.groups) {
					std::map<int, std::vector<int>> by_symbol;
					for (int e : grp) {
						by_symbol[row_v[static_cast<std::size_t>(e)]].push_back(e);
					}
					for (auto& [symbol, members] : by_symbol) {
						row.insert(row.end(), members.size(), symbol);
						new_groups.push_back(std::move(members));
					}
				}
				if (best_row && row > *best_row) {
					continue;
				}
				if (!best_row || row < *best_row) {
					best_row = row;
					next.clear();
					index.clear();
				}
				State ns;
				ns.prefix = st.prefix;
				ns.prefix.push_back(v);
				ns.remaining = st.remaining;
				ns.remaining.erase(
				    std::find(ns.remaining.begin(), ns.remaining.end(), v));
				ns.groups = std::move(new_groups);
				Sig sig{ns.remaining, ns.groups};
				for (auto& grp : sig.second) {
					std::sort(grp.begin(), grp.end());
				}
				auto it = index.find(sig);
				if (it == index.end()) {
					index.emplace(std::move(sig), next.size());
					next.push_back(std::move(ns));
				} else if (vkeys_of(ns.prefix) < vkeys_of(next[it->second].prefix)) {
					next[it->second] = std::move(ns);
				}
			}
		}
		states = std::move(next);
	}

	std::optional<
	    std::tuple<std::vector<LabelKey>, std::vector<LabelKey>, std::vector<LabelKey>>>
	    best_key;
	Order best;
	for (const State& st : states) {
		std::vector<int> edge_order;
		for (auto grp : st.groups) {
			std::sort(grp.begin(), grp.end(), [&](int a, int b) {
				return std::tie(ekey[static_cast<std::size_t>(a)], a) <
				       std::tie(ekey[static_cast<std::size_t>(b)], b);
			});
			edge_order.insert(edge_order.end(), grp.begin(), grp.end());
		}
		std::vector<LabelKey> ukeys;
		std::vector<LabelKey> dkeys;
		for (int e : edge_order) {
			const auto ue = static_cast<std::size_t>(e);
			(edges[ue].is_directed() ? dkeys : ukeys).push_back(ekey[ue]);
		}
		auto key =
		    std::make_tuple(vkeys_of(st.prefix), std::move(ukeys), std::move(dkeys));
		if (!best_key || key < *best_key) {
			best_key = std::move(key);
			best = {st.prefix, std::move(edge_order)};
		}
	}
	return best;
}

Order canonical_order(const Graph& g, CanonicalForm form) {
	return form == CanonicalForm::refined ? refined_order(g) : lexmin_order(g);
}

Graph relabel(const Graph& g, const std::vector<int>& vertex_order,
              const std::vector<int>& edge_order) {
	std::vector<int> fresh(static_cast<std::size_t>(g.num_vertices()));
	for (std::size_t i = 0; i < vertex_order.size(); ++i) {
		fresh[static_cast<std::size_t>(vertex_order[i])] = static_cast<int>(i);
	}
	auto rename = [&](const IntSet& vs) {
		std::vector<int> out;
		out.reserve(vs.size());
		for (int v : vs) {
			out.push_back(fresh[static_cast<std::size_t>(v)]);
		}
		return out;
	};
	std::vector<Edge> edges;
	edges.reserve(edge_order.size());
	for (int e : edge_order) {
		const Edge& edge = g.edges()[static_cast<std::size_t>(e)];
		if (edge.is_directed()) {
			edges.push_back(Edge::directed(rename(edge.tail()), rename(edge.head()),
			                               edge.labels()));
		} else {
			edges.push_back(Edge::undirected(rename(edge.vertices()), edge.labels()));
		}
	}
	std::vector<IntSet> vlabels;
	vlabels.reserve(vertex_order.size());
	for (int v : vertex_order) {
		vlabels.push_back(g.vertex_labels()[static_cast<std::size_t>(v)]);
	}
	return Graph(g.num_vertices(), std::move(edges), std::move(vlabels), g.alphabets());
}

Graph canonical_graph(const Graph& g, CanonicalForm form) {
	const Order o = canonical_order(g, form);
	return relabel(g, o.first, o.second);
}

bool is_isomorphic(const Graph& g, const Graph& h) {
	if (g.num_vertices() != h.num_vertices() || g.num_edges() != h.num_edges() ||
	    g.undirected_edges().size() != h.undirected_edges().size()) {
		return false;
	}
	Refined a(g);
	a.run();
	Refined b(h);
	b.run();
	return a.cert() == b.cert();
}

} // namespace itgm::codes

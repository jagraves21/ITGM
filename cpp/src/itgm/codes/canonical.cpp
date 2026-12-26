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
#include "itgm/interrupt.hpp"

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

// -- refined ----------------------------------------------------------------------

using Adj = std::vector<std::pair<int, int>>; // (node, symbol), sorted
using Column = std::pair<int, std::vector<std::pair<int, int>>>;
using Cert =
    std::tuple<std::vector<Column>, std::vector<LabelKey>, std::vector<LabelKey>>;

// A node's count of neighbors in a splitter cell, by symbol. Keys compare as
// (BOTH count, PLUS count, MINUS count), as Python's packed integers do.
struct Count {
	std::uint32_t both = 0;
	std::uint32_t plus = 0;
	std::uint32_t minus = 0;

	void add(int symbol) {
		if (symbol == MINUS) {
			++minus;
		} else if (symbol == PLUS) {
			++plus;
		} else {
			++both;
		}
	}
	friend bool operator<(const Count& a, const Count& b) {
		return std::tie(a.both, a.plus, a.minus) < std::tie(b.both, b.plus, b.minus);
	}
	friend bool operator!=(const Count& a, const Count& b) {
		return a < b || b < a;
	}
};

// An ordered partition: lab lists the nodes cell by cell, cell[x] is the start of
// x's cell and end[s] the end of the cell starting at s.
struct Partition {
	std::vector<int> lab;
	std::vector<int> cell;
	std::vector<int> end;
};

// Individualization-refinement search on one connected component; the steps
// follow Python's _Refined one for one. Nodes 0 .. n-1 are the vertices and
// n .. n+E-1 the edges.
class Refined {
public:
	Refined(std::vector<LabelKey> vkey, std::vector<int> kind,
	        std::vector<LabelKey> ekey,
	        std::vector<std::vector<std::pair<int, int>>> columns)
	    : n_(static_cast<int>(vkey.size())), vkey_(std::move(vkey)),
	      kind_(std::move(kind)), ekey_(std::move(ekey)), columns_(std::move(columns)) {
		const std::size_t n = vkey_.size();
		const std::size_t size = n + kind_.size();
		adj_.resize(size);
		for (std::size_t e = 0; e < columns_.size(); ++e) {
			auto& col = columns_[e];
			std::sort(col.begin(), col.end());
			for (auto [v, rel] : col) {
				adj_[static_cast<std::size_t>(v)].emplace_back(static_cast<int>(n + e),
				                                               rel);
				adj_[n + e].emplace_back(v, rel);
			}
		}
		for (auto& a : adj_) {
			std::sort(a.begin(), a.end());
		}

		using Key = std::pair<int, LabelKey>;
		std::vector<Key> keys;
		keys.reserve(size);
		for (const auto& k : vkey_) {
			keys.emplace_back(0, k);
		}
		for (std::size_t e = 0; e < kind_.size(); ++e) {
			keys.emplace_back(1 + kind_[e], ekey_[e]);
		}
		Partition& p = root_;
		p.lab.resize(size);
		std::iota(p.lab.begin(), p.lab.end(), 0);
		std::stable_sort(p.lab.begin(), p.lab.end(), [&](int a, int b) {
			return keys[static_cast<std::size_t>(a)] <
			       keys[static_cast<std::size_t>(b)];
		});
		p.cell.assign(size, 0);
		p.end.assign(size, 0);
		std::vector<int> queue;
		std::size_t s = 0;
		for (std::size_t i = 1; i <= size; ++i) {
			if (i == size || keys[static_cast<std::size_t>(p.lab[i])] !=
			                     keys[static_cast<std::size_t>(p.lab[s])]) {
				for (std::size_t j = s; j < i; ++j) {
					p.cell[static_cast<std::size_t>(p.lab[j])] = static_cast<int>(s);
				}
				p.end[s] = static_cast<int>(i);
				queue.push_back(static_cast<int>(s));
				s = i;
			}
		}
		count_.assign(size, Count{});
		touched_flag_.assign(size, 0);
		pending_.assign(size, 0);
		refine(p, std::move(queue));
	}

	// Searches the tree and returns the best leaf's certificate; the orders are in
	// vorder() and eorder().
	const Cert& run();
	const std::vector<int>& vorder() const {
		return best_->vorder;
	}
	const std::vector<std::vector<int>>& automorphisms() const {
		return automorphisms_;
	}
	// Pairs of vertices in exactly the same edges, which can be swapped.
	const std::set<std::pair<int, int>>& twins() const {
		return twins_;
	}

private:
	struct Best {
		Cert cert;
		std::vector<int> vorder;
	};
	struct Frame {
		Partition part;
		std::vector<int> prefix;
		std::vector<int> target;
		std::size_t next = 0;
		std::vector<int> explored;
		std::map<Adj, int> twins; // the explored vertices by their neighbors
		std::vector<int> roots;
		std::size_t roots_from = static_cast<std::size_t>(-1);
	};

	// Refines p in place until it is equitable. Each splitter cell, first in,
	// first out, splits every cell by its members' counts of neighbors in the
	// splitter; the fragments go in order of their counts, and all of them join
	// the queue if the split cell was waiting there, all but the first largest
	// otherwise.
	void refine(Partition& p, std::vector<int> queue) {
		for (int s : queue) {
			pending_[static_cast<std::size_t>(s)] = 1;
		}
		std::vector<int> touched_nodes;
		std::vector<int> touched_cells;
		std::vector<int> starts;
		for (std::size_t head = 0; head < queue.size(); ++head) {
			const int s = queue[head];
			pending_[static_cast<std::size_t>(s)] = 0;
			touched_nodes.clear();
			for (int i = s; i < p.end[static_cast<std::size_t>(s)]; ++i) {
				const int x = p.lab[static_cast<std::size_t>(i)];
				for (auto [y, rel] : adj_[static_cast<std::size_t>(x)]) {
					auto& flag = touched_flag_[static_cast<std::size_t>(y)];
					if (!flag) {
						flag = 1;
						touched_nodes.push_back(y);
					}
					count_[static_cast<std::size_t>(y)].add(rel);
				}
			}
			touched_cells.clear();
			for (int y : touched_nodes) {
				touched_cells.push_back(p.cell[static_cast<std::size_t>(y)]);
			}
			std::sort(touched_cells.begin(), touched_cells.end());
			touched_cells.erase(std::unique(touched_cells.begin(), touched_cells.end()),
			                    touched_cells.end());
			for (int c : touched_cells) {
				const int e = p.end[static_cast<std::size_t>(c)];
				auto first = p.lab.begin() + c;
				auto last = p.lab.begin() + e;
				const Count& k0 = count_[static_cast<std::size_t>(*first)];
				const bool uniform = std::all_of(first, last, [&](int x) {
					return !(count_[static_cast<std::size_t>(x)] != k0);
				});
				if (uniform) {
					continue;
				}
				std::stable_sort(first, last, [&](int a, int b) {
					return count_[static_cast<std::size_t>(a)] <
					       count_[static_cast<std::size_t>(b)];
				});
				starts.clear();
				int i = c;
				for (int j = c + 1; j <= e; ++j) {
					if (j == e || count_[static_cast<std::size_t>(
					                  p.lab[static_cast<std::size_t>(j)])] !=
					                  count_[static_cast<std::size_t>(
					                      p.lab[static_cast<std::size_t>(i)])]) {
						for (int t = i; t < j; ++t) {
							p.cell[static_cast<std::size_t>(
							    p.lab[static_cast<std::size_t>(t)])] = i;
						}
						p.end[static_cast<std::size_t>(i)] = j;
						starts.push_back(i);
						i = j;
					}
				}
				int largest = -1;
				if (!pending_[static_cast<std::size_t>(c)]) {
					int best = -1;
					for (int t : starts) {
						const int sz = p.end[static_cast<std::size_t>(t)] - t;
						if (sz > best) {
							best = sz;
							largest = t;
						}
					}
				} else {
					largest = c;
				}
				for (int t : starts) {
					if (t != largest) {
						queue.push_back(t);
						pending_[static_cast<std::size_t>(t)] = 1;
					}
				}
			}
			for (int y : touched_nodes) {
				touched_flag_[static_cast<std::size_t>(y)] = 0;
				count_[static_cast<std::size_t>(y)] = Count{};
			}
		}
	}

	void leaf(const std::vector<int>& lab) {
		std::vector<int> vorder(lab.begin(), lab.begin() + n_);
		std::vector<int> row(static_cast<std::size_t>(n_));
		for (std::size_t i = 0; i < vorder.size(); ++i) {
			row[static_cast<std::size_t>(vorder[i])] = static_cast<int>(i);
		}
		Cert cert = certificate(row, vorder, vkey_, kind_, ekey_, columns_, nullptr);
		if (!best_ || cert < best_->cert) {
			best_ = Best{std::move(cert), std::move(vorder)};
		} else if (cert == best_->cert) {
			// vorder[i] -> best[i] is an automorphism.
			std::vector<int> perm(static_cast<std::size_t>(n_));
			for (std::size_t i = 0; i < vorder.size(); ++i) {
				perm[static_cast<std::size_t>(vorder[i])] = best_->vorder[i];
			}
			automorphisms_.push_back(std::move(perm));
		}
	}

public:
	// The certificate of the order with vertex v in row row[v]; the edge order
	// goes to eorder when it is not null.
	static Cert
	certificate(const std::vector<int>& row, const std::vector<int>& vorder,
	            const std::vector<LabelKey>& vkey, const std::vector<int>& kind,
	            const std::vector<LabelKey>& ekey,
	            const std::vector<std::vector<std::pair<int, int>>>& columns,
	            std::vector<int>* eorder) {
		const std::size_t num_edges = columns.size();
		std::vector<std::vector<std::pair<int, int>>> col(num_edges);
		for (std::size_t e = 0; e < num_edges; ++e) {
			for (auto [v, rel] : columns[e]) {
				col[e].emplace_back(row[static_cast<std::size_t>(v)], rel);
			}
			std::sort(col[e].begin(), col[e].end());
		}
		std::vector<int> cols(num_edges);
		std::iota(cols.begin(), cols.end(), 0);
		std::sort(cols.begin(), cols.end(), [&](int a, int b) {
			const auto ua = static_cast<std::size_t>(a);
			const auto ub = static_cast<std::size_t>(b);
			return std::tie(kind[ua], col[ua], ekey[ua], a) <
			       std::tie(kind[ub], col[ub], ekey[ub], b);
		});
		Cert cert;
		auto& [columns_out, vkeys, ekeys] = cert;
		for (int e : cols) {
			const auto ue = static_cast<std::size_t>(e);
			columns_out.emplace_back(kind[ue], std::move(col[ue]));
			ekeys.push_back(ekey[ue]);
		}
		for (int v : vorder) {
			vkeys.push_back(vkey[static_cast<std::size_t>(v)]);
		}
		if (eorder) {
			*eorder = std::move(cols);
		}
		return cert;
	}

private:
	// The orbit roots under the automorphisms found that fix every vertex of fixed.
	std::vector<int> orbits(const std::vector<int>& fixed) const {
		std::vector<int> parent(static_cast<std::size_t>(n_));
		std::iota(parent.begin(), parent.end(), 0);
		auto find = [&](int x) {
			while (parent[static_cast<std::size_t>(x)] != x) {
				auto& q = parent[static_cast<std::size_t>(x)];
				q = parent[static_cast<std::size_t>(q)];
				x = q;
			}
			return x;
		};
		for (const auto& perm : automorphisms_) {
			const bool fixes = std::all_of(fixed.begin(), fixed.end(), [&](int v) {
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

	// The vertices of the first vertex cell with more than one member, sorted.
	std::vector<int> target(const Partition& p) const {
		int s = 0;
		while (s < n_) {
			const int e = p.end[static_cast<std::size_t>(s)];
			if (e - s > 1) {
				std::vector<int> out(p.lab.begin() + s, p.lab.begin() + e);
				std::sort(out.begin(), out.end());
				return out;
			}
			s = e;
		}
		return {};
	}

	// Pushes a frame for the node with partition p, or records its leaf.
	void enter(std::vector<Frame>& stack, Partition p, std::vector<int> prefix) {
		detail::poll_interrupt();
		std::vector<int> t = target(p);
		if (t.empty()) {
			leaf(p.lab);
			return;
		}
		Frame f;
		f.part = std::move(p);
		f.prefix = std::move(prefix);
		f.target = std::move(t);
		stack.push_back(std::move(f));
	}

	int n_;
	std::vector<LabelKey> vkey_;
	std::vector<int> kind_;
	std::vector<LabelKey> ekey_;
	std::vector<std::vector<std::pair<int, int>>> columns_;
	std::vector<Adj> adj_;
	Partition root_;
	std::vector<Count> count_;
	std::vector<char> touched_flag_;
	std::vector<char> pending_;
	std::optional<Best> best_;
	std::vector<std::vector<int>> automorphisms_;
	std::set<std::pair<int, int>> twins_;
};

const Cert& Refined::run() {
	std::vector<Frame> stack;
	enter(stack, root_, {});
	while (!stack.empty()) {
		Frame& frame = stack.back();
		if (frame.next == frame.target.size()) {
			stack.pop_back();
			continue;
		}
		const int w = frame.target[frame.next++];
		const Adj& aw = adj_[static_cast<std::size_t>(w)];
		if (const auto twin = frame.twins.find(aw); twin != frame.twins.end()) {
			twins_.emplace(twin->second, w);
			continue;
		}
		if (!frame.explored.empty()) {
			if (frame.roots_from != automorphisms_.size()) {
				frame.roots = orbits(frame.prefix);
				frame.roots_from = automorphisms_.size();
			}
			const int rw = frame.roots[static_cast<std::size_t>(w)];
			const bool seen =
			    std::any_of(frame.explored.begin(), frame.explored.end(), [&](int v) {
				    return frame.roots[static_cast<std::size_t>(v)] == rw;
			    });
			if (seen) {
				continue;
			}
		}
		frame.explored.push_back(w);
		frame.twins.emplace(aw, w);
		Partition p = frame.part;
		const int c = p.cell[static_cast<std::size_t>(w)];
		const int e = p.end[static_cast<std::size_t>(c)];
		auto it = std::find(p.lab.begin() + c, p.lab.begin() + e, w);
		std::iter_swap(p.lab.begin() + c, it);
		if (e > c + 1) {
			for (int i = c + 1; i < e; ++i) {
				p.cell[static_cast<std::size_t>(p.lab[static_cast<std::size_t>(i)])] =
				    c + 1;
			}
			p.end[static_cast<std::size_t>(c + 1)] = e;
		}
		p.end[static_cast<std::size_t>(c)] = c + 1;
		refine(p, {c});
		std::vector<int> prefix = frame.prefix; // frame may move when stack grows
		prefix.push_back(w);
		enter(stack, std::move(p), std::move(prefix));
	}
	return best_->cert;
}

// A graph's vertices and edges as the refined search takes them.
struct Elements {
	std::vector<std::vector<std::pair<int, int>>> columns;
	std::vector<int> kind;
	std::vector<LabelKey> vkey;
	std::vector<LabelKey> ekey;
};

// The finished search of one connected component, which numbers the component's
// vertices by their place in vertices.
struct Component {
	Cert cert;
	std::vector<int> vorder; // vertices of the graph
	std::vector<int> vertices;
	std::vector<std::vector<int>> automorphisms;
	std::set<std::pair<int, int>> twins;
};

Elements elements_of(const Graph& g) {
	Elements x;
	const int n = g.num_vertices();
	const auto rows = cells_of(g);
	auto& [columns, kind, vkey, ekey] = x;
	columns.resize(g.edges().size());
	for (int v = 0; v < n; ++v) {
		for (auto [e, rel] : rows[static_cast<std::size_t>(v)]) {
			columns[static_cast<std::size_t>(e)].emplace_back(v, rel);
		}
	}
	for (const auto& e : g.edges()) {
		kind.push_back(e.is_directed() ? 1 : 0);
		ekey.push_back(label_key(e.labels()));
	}
	for (const auto& s : g.vertex_labels()) {
		vkey.push_back(label_key(s));
	}
	return x;
}

// Every component, ordered by certificate (ties by smallest vertex).
std::vector<Component> search_components(int n, const Elements& x) {
	const auto& [columns, kind, vkey, ekey] = x;
	const std::size_t num_edges = columns.size();
	std::vector<int> parent(static_cast<std::size_t>(n));
	std::iota(parent.begin(), parent.end(), 0);
	auto find = [&](int x) {
		while (parent[static_cast<std::size_t>(x)] != x) {
			auto& q = parent[static_cast<std::size_t>(x)];
			q = parent[static_cast<std::size_t>(q)];
			x = q;
		}
		return x;
	};
	for (const auto& col : columns) {
		const int a = find(col.front().first);
		for (std::size_t i = 1; i < col.size(); ++i) {
			const int b = find(col[i].first);
			if (a != b) {
				parent[static_cast<std::size_t>(b)] = a;
			}
		}
	}
	// Components in order of their smallest vertex.
	std::vector<int> index(static_cast<std::size_t>(n), -1);
	std::vector<std::pair<std::vector<int>, std::vector<int>>> members;
	for (int v = 0; v < n; ++v) {
		auto& i = index[static_cast<std::size_t>(find(v))];
		if (i < 0) {
			i = static_cast<int>(members.size());
			members.emplace_back();
		}
		members[static_cast<std::size_t>(i)].first.push_back(v);
	}
	for (std::size_t e = 0; e < num_edges; ++e) {
		const int i = index[static_cast<std::size_t>(find(columns[e].front().first))];
		members[static_cast<std::size_t>(i)].second.push_back(static_cast<int>(e));
	}

	std::vector<Component> comps;
	std::vector<int> local(static_cast<std::size_t>(n));
	for (auto& [vs, es] : members) {
		for (std::size_t i = 0; i < vs.size(); ++i) {
			local[static_cast<std::size_t>(vs[i])] = static_cast<int>(i);
		}
		std::vector<LabelKey> cv;
		for (int v : vs) {
			cv.push_back(vkey[static_cast<std::size_t>(v)]);
		}
		std::vector<int> ck;
		std::vector<LabelKey> ce;
		std::vector<std::vector<std::pair<int, int>>> ccols;
		for (int e : es) {
			const auto ue = static_cast<std::size_t>(e);
			ck.push_back(kind[ue]);
			ce.push_back(ekey[ue]);
			auto& col = ccols.emplace_back();
			for (auto [v, rel] : columns[ue]) {
				col.emplace_back(local[static_cast<std::size_t>(v)], rel);
			}
		}
		Refined r(std::move(cv), std::move(ck), std::move(ce), std::move(ccols));
		Cert cert = r.run();
		std::vector<int> vorder;
		for (int v : r.vorder()) {
			vorder.push_back(vs[static_cast<std::size_t>(v)]);
		}
		comps.push_back({std::move(cert), std::move(vorder), std::move(vs),
		                 r.automorphisms(), r.twins()});
	}
	std::stable_sort(comps.begin(), comps.end(),
	                 [](const auto& a, const auto& b) { return a.cert < b.cert; });
	return comps;
}

// The refined canonical form: its certificate and its vertex and edge orders.
// Each connected component gets its own search; the components are ordered by
// their certificates (ties by their smallest vertex), and the edges by their
// columns, as at a leaf.
Cert refined(const Graph& g, Order* order) {
	const int n = g.num_vertices();
	const Elements x = elements_of(g);
	const auto& [columns, kind, vkey, ekey] = x;
	std::vector<int> vorder;
	for (const Component& comp : search_components(n, x)) {
		vorder.insert(vorder.end(), comp.vorder.begin(), comp.vorder.end());
	}
	std::vector<int> row(static_cast<std::size_t>(n));
	for (std::size_t i = 0; i < vorder.size(); ++i) {
		row[static_cast<std::size_t>(vorder[i])] = static_cast<int>(i);
	}
	std::vector<int> eorder;
	Cert cert = Refined::certificate(row, vorder, vkey, kind, ekey, columns, &eorder);
	if (order) {
		*order = {std::move(vorder), std::move(eorder)};
	}
	return cert;
}

} // namespace

Order refined_order(const Graph& g) {
	Order order;
	refined(g, &order);
	return order;
}

std::vector<std::vector<int>> automorphism_generators(const Graph& g) {
	const auto comps = search_components(g.num_vertices(), elements_of(g));
	std::vector<int> identity(static_cast<std::size_t>(g.num_vertices()));
	std::iota(identity.begin(), identity.end(), 0);
	std::vector<std::vector<int>> found;
	const auto at = [](auto& items, int i) -> auto& {
		return items[static_cast<std::size_t>(i)];
	};
	for (std::size_t i = 0; i < comps.size(); ++i) {
		const Component& comp = comps[i];
		const std::vector<int>& vs = comp.vertices;
		for (const auto& perm : comp.automorphisms) {
			auto a = identity;
			for (std::size_t v = 0; v < perm.size(); ++v) {
				at(a, vs[v]) = at(vs, perm[v]);
			}
			found.push_back(std::move(a));
		}
		for (const auto& [v, w] : comp.twins) {
			auto a = identity;
			std::swap(at(a, at(vs, v)), at(a, at(vs, w)));
			found.push_back(std::move(a));
		}
		if (i > 0 && comps[i - 1].cert == comp.cert) { // swap two equal components
			auto a = identity;
			for (std::size_t j = 0; j < comp.vorder.size(); ++j) {
				const int v = comps[i - 1].vorder[j];
				const int w = comp.vorder[j];
				at(a, v) = w;
				at(a, w) = v;
			}
			found.push_back(std::move(a));
		}
	}
	return found;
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
	return refined(g, nullptr) == refined(h, nullptr);
}

} // namespace itgm::codes

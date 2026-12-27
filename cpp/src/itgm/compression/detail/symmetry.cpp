#include "itgm/compression/detail/symmetry.hpp"

#include <algorithm>
#include <cstddef>
#include <iterator>
#include <map>
#include <numeric>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/permutations.hpp"

namespace itgm::compression::detail {

namespace {

using codes::Permutation;

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

// Some of a pattern's edges, once each vertex x is replaced by to(x), in order.
template <typename To>
std::vector<Edge> moved(const Graph& pattern, const std::vector<int>& edges, To to) {
	const auto side = [&](const IntSet& vertices) {
		IntSet out;
		for (int x : vertices) {
			out.push_back(to(x));
		}
		return out;
	};
	std::vector<Edge> out;
	for (int k : edges) {
		const Edge& e = pattern.edges()[at(k)];
		out.push_back(e.is_directed()
		                  ? Edge::directed(side(e.tail()), side(e.head()), e.labels())
						  : Edge::undirected(side(e.vertices()), e.labels()));
	}
	std::sort(out.begin(), out.end());
	return out;
}

// Whether swapping two vertices is an automorphism.
bool can_swap(const Graph& pattern, int x, int y) {
	const std::vector<int>& at_x = pattern.incident_edges(x);
	const std::vector<int>& at_y = pattern.incident_edges(y);
	if (pattern.vertex_labels()[at(x)] != pattern.vertex_labels()[at(y)] ||
	    at_x.size() != at_y.size()) {
		return false;
	}
	std::vector<int> edges;
	std::set_union(at_x.begin(), at_x.end(), at_y.begin(), at_y.end(),
	               std::back_inserter(edges));
	return moved(pattern, edges, [](int z) { return z; }) ==
	       moved(pattern, edges, [&](int z) { return z == x   ? y
		                                             : z == y ? x
		                                                      : z; });
}

// pattern with vertex labels that also tell the members of a class apart by their
// order, so that its automorphisms are those that keep the order.
Graph with_order(const Graph& pattern, const std::vector<std::vector<int>>& classes) {
	const std::size_t n = pattern.vertex_labels().size();
	std::vector<int> rank(n, 0);
	for (const std::vector<int>& xs : classes) {
		for (std::size_t i = 0; i < xs.size(); ++i) {
			rank[at(xs[i])] = static_cast<int>(i);
		}
	}
	std::map<std::pair<IntSet, int>, int> number;
	std::vector<IntSet> labels;
	for (std::size_t x = 0; x < n; ++x) {
		const auto it = number.try_emplace({pattern.vertex_labels()[x], rank[x]},
		                                   static_cast<int>(number.size()));
		labels.push_back({it.first->second});
	}
	const Alphabets alphabets(static_cast<int>(number.size()),
	                          pattern.alphabets().undirected(),
	                          pattern.alphabets().directed());
	return Graph(pattern.num_vertices(), pattern.edges(), std::move(labels), alphabets);
}

} // namespace

std::vector<std::vector<int>> twins(const Graph& pattern) {
	const int n = pattern.num_vertices();
	std::vector<int> root(at(n));
	std::iota(root.begin(), root.end(), 0);
	const auto find = [&](int x) {
		while (root[at(x)] != x) {
			root[at(x)] = root[at(root[at(x)])];
			x = root[at(x)];
		}
		return x;
	};

	// Two vertices without a common edge can be swapped if their edges look the same
	// with the vertex itself, here called n, left open.
	std::map<std::pair<IntSet, std::vector<Edge>>, int> alike;
	for (int x = 0; x < n; ++x) {
		auto around = moved(pattern, pattern.incident_edges(x),
		                    [&](int z) { return z == x ? n : z; });
		root[at(x)] =
		    alike.try_emplace({pattern.vertex_labels()[at(x)], std::move(around)}, x)
		        .first->second;
	}
	for (const Edge& edge : pattern.edges()) {
		std::vector<int> tried;
		for (int x : edge.all_vertices()) {
			const bool known = std::any_of(tried.begin(), tried.end(), [&](int y) {
				if (find(x) == find(y)) {
					return true;
				}
				if (!can_swap(pattern, x, y)) {
					return false;
				}
				root[at(find(x))] = find(y);
				return true;
			});
			if (!known) {
				tried.push_back(x);
			}
		}
	}
	std::vector<std::vector<int>> classes(at(n));
	std::vector<int> number(at(n), -1); // of each root's class, by smallest member
	int count = 0;
	for (int x = 0; x < n; ++x) {
		int& i = number[at(find(x))];
		if (i < 0) {
			i = count++;
		}
		classes[at(i)].push_back(x);
	}
	classes.erase(std::remove_if(classes.begin(), classes.end(),
	                             [](const auto& xs) { return xs.size() < 2; }),
	              classes.end());
	return classes;
}

std::vector<std::pair<int, int>> first_way(const Graph& pattern) {
	const int n = pattern.num_vertices();
	const std::vector<std::vector<int>> classes = twins(pattern);
	std::vector<std::pair<int, int>> pairs;
	for (const std::vector<int>& xs : classes) {
		for (std::size_t i = 1; i < xs.size(); ++i) {
			pairs.emplace_back(xs[i - 1], xs[i]);
		}
	}
	// What is left of the group once the order of twins is fixed.
	std::vector<Permutation> generators =
	    codes::reduced(codes::automorphism_generators(with_order(pattern, classes)), n);
	for (int x = 0; x < n && !generators.empty(); ++x) {
		// Every point that the group turns x into, with a member that does it.
		std::map<int, Permutation> reached{{x, codes::identity(n)}};
		std::vector<int> queue{x};
		for (std::size_t i = 0; i < queue.size(); ++i) {
			const int y = queue[i];
			for (const Permutation& a : generators) {
				if (reached.count(a[at(y)]) == 0) {
					reached.emplace(a[at(y)], codes::compose(a, reached.at(y)));
					queue.push_back(a[at(y)]);
				}
			}
		}
		if (reached.size() == 1) {
			continue;
		}
		// Those that fix x, by Schreier's lemma.
		std::vector<Permutation> fixing;
		for (const auto& [y, b] : reached) {
			if (y != x) {
				pairs.emplace_back(x, y);
			}
			for (const Permutation& a : generators) {
				fixing.push_back(codes::compose(codes::inverse(reached.at(a[at(y)])),
				                                codes::compose(a, b)));
			}
		}
		generators = codes::reduced(fixing, n);
	}
	return pairs;
}

} // namespace itgm::compression::detail

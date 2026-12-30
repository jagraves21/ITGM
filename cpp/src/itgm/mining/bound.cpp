#include "itgm/mining/bound.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <string>
#include <unordered_map>

#include "itgm/codes/integers.hpp"
#include "itgm/codes/matrix.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/compression/header.hpp"
#include "itgm/compression/scheme.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"
#include "itgm/mining/extend.hpp"

namespace itgm::mining {

namespace {

// The most steps that inner_edges takes to list the sets of one size.
constexpr std::size_t most_steps = 500'000;

// How many vertices with many instances hubs looks for, one after another.
constexpr int most_hubs = 40;

// What a bound may be above the threshold, because of rounding.
constexpr double slack = 1e-6;

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

int pairs_of(int p) {
	return p * (p - 1) / 2;
}

// lg n, rounded up unless lengths are theoretical.
double lg(int n, bool theoretical) {
	const auto x = static_cast<std::uint64_t>(n);
	return theoretical ? std::log2(static_cast<double>(n))
	                   : static_cast<double>(codes::ceil_lg(x));
}

Neighbors neighbors(const Graph& data) {
	Neighbors out(at(data.num_vertices()));
	for (const Edge& e : data.edges()) {
		const int u = e.vertices().front();
		const int v = e.vertices().back();
		out[at(u)].push_back(v);
		out[at(v)].push_back(u);
	}
	for (auto& near : out) {
		std::sort(near.begin(), near.end());
	}
	return out;
}

bool contains(const std::vector<int>& sorted, int v) {
	return std::binary_search(sorted.begin(), sorted.end(), v);
}

compression::Scheme scheme_of(const Graph& data, const GraphType& type) {
	return {data, type, data.alphabets(), compression::Mode::lossless,
	        compression::content_type(data, type)};
}

// How many instances, and what they may cost in all.
using Left = std::vector<std::pair<std::size_t, double>>;

// Keeps those numbers k for which the k smallest weights add up to no more than what
// goes with them.
void keep_affordable(Left& left, std::vector<double> weights) {
	std::sort(weights.begin(), weights.end());
	Left out;
	double total = 0;
	std::size_t taken = 0;
	for (const auto& [k, most] : left) {
		if (k > weights.size()) {
			break;
		}
		while (taken < k) {
			total += weights[taken++];
		}
		if (total <= most) {
			out.emplace_back(k, most);
		}
	}
	left = std::move(out);
}

} // namespace

void check_bounded(const Dataset& data) {
	const GraphType t = data.minimal_type();
	std::string wrong;
	if (!data.is_single()) {
		wrong = "a collection of graphs";
	} else if (t.directedness != Directedness::undirected) {
		wrong = "directed edges";
	} else if (t.hyper) {
		wrong = "hyperedges";
	} else if (t.loops) {
		wrong = "loops";
	} else if (t.multi) {
		wrong = "parallel edges";
	} else if (std::any_of(std::begin(parts), std::end(parts), [&](Part part) {
		           return t.labeling(part) == Labeling::multi;
	           })) {
		wrong = "several labels on one vertex or edge";
	}
	if (!wrong.empty()) {
		throw MiningError("a branch-and-bound search cannot handle " + wrong);
	}
}

std::vector<std::vector<int>> inner_edges(const Neighbors& near, int largest) {
	const std::size_t n = near.size();
	std::vector<std::vector<int>> out(at(largest) + 1, std::vector<int>(n, 0));
	std::unordered_map<Key, int, KeyHash> sets;
	for (std::size_t v = 0; v < n; ++v) {
		sets.emplace(Key{static_cast<int>(v)}, 0);
	}
	const auto few_steps = [&] {
		std::size_t steps = 0;
		for (const auto& item : sets) {
			for (int v : item.first) {
				steps += near[at(v)].size();
			}
		}
		return steps <= most_steps;
	};
	int p = 1;
	while (p < largest && few_steps()) {
		++p;
		std::unordered_map<Key, int, KeyHash> larger;
		for (const auto& [set, inside] : sets) {
			itgm::detail::poll_interrupt();
			for (int u : set) {
				for (int v : near[at(u)]) {
					if (contains(set, v)) {
						continue;
					}
					Key grown = set;
					grown.insert(std::upper_bound(grown.begin(), grown.end(), v), v);
					const auto [it, is_new] = larger.emplace(std::move(grown), inside);
					if (is_new) {
						for (int w : set) {
							it->second += contains(near[at(v)], w) ? 1 : 0;
						}
					}
				}
			}
		}
		sets = std::move(larger);
		for (const auto& [set, inside] : sets) {
			for (int v : set) {
				int& most = out[at(p)][at(v)];
				most = std::max(most, inside);
			}
		}
	}
	if (p == 1 && largest >= 2) {
		p = 2;
		for (std::size_t v = 0; v < n; ++v) {
			out[2][v] = near[v].empty() ? 0 : 1;
		}
	}
	// The most edges inside any set of so many vertices, connected or not.
	std::vector<int> free(at(largest) + 1, 0);
	for (int a = 2; a <= largest; ++a) {
		if (a > p) {
			for (std::size_t v = 0; v < n; ++v) {
				// Those of a set of a - 1 vertices with v, whose part with v has b.
				int with_v = 0;
				for (int b = 1; b < a; ++b) {
					with_v = std::max(with_v, out[at(b)][v] + free[at(a - 1 - b)]);
				}
				const int total = (a - 1) * with_v + free[at(a - 1)];
				out[at(a)][v] = std::min(total / (a - 2), pairs_of(a));
			}
		}
		for (int b = 1; b < a; ++b) {
			free[at(a)] = std::max(free[at(a)], free[at(b)] + free[at(a - b)]);
		}
		for (int inside : out[at(a)]) {
			free[at(a)] = std::max(free[at(a)], inside);
		}
	}
	return out;
}

std::vector<int> hubs(const std::vector<int>& rows, std::size_t p, int n) {
	const std::size_t total = rows.size() / p;
	std::vector<int> count(at(n), 0);
	for (int v : rows) {
		++count[at(v)];
	}
	std::vector<int> out(total, -1);
	std::vector<std::size_t> left(total);
	std::iota(left.begin(), left.end(), std::size_t{0});
	const auto begin = [&](std::size_t i) { return rows.data() + i * p; };
	for (int round = 0; round < most_hubs && !left.empty(); ++round) {
		const auto hub = static_cast<int>(std::max_element(count.begin(), count.end()) -
		                                  count.begin());
		std::vector<std::size_t> others;
		for (std::size_t i : left) {
			if (std::find(begin(i), begin(i) + p, hub) == begin(i) + p) {
				others.push_back(i);
				continue;
			}
			out[i] = hub;
			std::for_each(begin(i), begin(i) + p, [&](int v) { --count[at(v)]; });
		}
		left = std::move(others);
	}
	for (std::size_t i : left) {
		out[i] = *std::max_element(begin(i), begin(i) + p, [&](int a, int b) {
			return count[at(a)] < count[at(b)];
		});
	}
	return out;
}

// The instances of the pattern that Bound::allows looks at.
struct Bound::Instances {
	const std::vector<int>& rows;
	std::size_t p;
	std::vector<int> degrees; // the sum of those of the vertices
	std::vector<int> inside;  // the edges between two of the vertices
	std::vector<int> hubs;    // empty until they are needed

	std::size_t size() const {
		return degrees.size();
	}
};

Bound::Bound(const Graph& data, int max_size,
             const std::optional<GraphType>& graph_type,
             const codes::CodeConfig& config, bool theoretical)
    : threshold_(std::numeric_limits<double>::infinity()),
      num_vertices_(static_cast<std::uint64_t>(data.num_vertices())),
      num_edges_(data.num_edges()), max_size_(max_size),
      type_(graph_type.value_or(data.minimal_type())), config_(config),
      theoretical_(theoretical), plain_(type_, data.alphabets(), config),
      code_(scheme_of(data, type_).compressed_type,
	        scheme_of(data, type_).compressed_alphabets, config),
      header_(static_cast<double>(compression::header_length(type_, false))),
      near_(neighbors(data)), inner_(inner_edges(near_, max_size + 1)), lowest_{0.0} {
	std::vector<std::size_t> degrees;
	for (const auto& near : near_) {
		if (!near.empty()) {
			degrees.push_back(near.size());
		}
	}
	std::sort(degrees.begin(), degrees.end());
	for (std::size_t d : degrees) {
		lowest_.push_back(lowest_.back() + static_cast<double>(d));
	}
}

codes::GraphStats Bound::stats(std::uint64_t n, std::uint64_t m, bool labeled) const {
	codes::GraphStats out;
	out.num_vertices = n;
	out.num_undirected = m;
	out.ones_plus = 2 * m;
	out.label_sizes[static_cast<std::size_t>(Part::vertex)] = {{labeled ? 1 : 0, n}};
	if (m != 0) {
		const bool edges = type_.labeling(Part::undirected) != Labeling::none;
		out.label_sizes[static_cast<std::size_t>(Part::undirected)] = {
		    {edges ? 1 : 0, m}};
	}
	return out;
}

const Bound::Costs& Bound::costs_of(int p, int q) {
	const auto found = costs_.find({p, q});
	if (found != costs_.end()) {
		return found->second;
	}
	return costs_.emplace(std::pair(p, q), work_out(p, q)).first->second;
}

Bound::Costs Bound::work_out(int p, int q) const {
	const auto vertices = static_cast<std::uint64_t>(p);
	const auto edges = static_cast<std::uint64_t>(q);
	const bool labeled = type_.labeling(Part::vertex) != Labeling::none;
	const codes::GraphStats pattern = stats(vertices, edges, labeled);
	const double plain = theoretical_ ? plain_.theoretical_length_of(pattern)
	                                  : static_cast<double>(plain_.length_of(pattern));
	const auto& inner = inner_[at(p)];
	const int densest = *std::max_element(inner.begin(), inner.end());
	const auto most = static_cast<std::uint64_t>(std::max(0, densest - q));
	Costs out;
	out.base.push_back(std::numeric_limits<double>::infinity());
	double saved = 0;
	const std::uint64_t last = std::min(num_vertices_ / vertices, num_edges_ / edges);
	for (std::uint64_t k = 1; k <= last; ++k) {
		itgm::detail::poll_interrupt();
		const std::uint64_t n = num_vertices_ - k * vertices + k;
		const std::uint64_t m = num_edges_ - k * edges;
		const codes::GraphStats compressed = stats(n, m, true);
		double others = 0;
		for (const codes::Component& c : code_.components()) {
			if (c.kind != codes::Component::Kind::plus_matrix) {
				others +=
				    theoretical_
				        ? code_.component_theoretical_length(c, compressed)
						: static_cast<double>(code_.component_length(c, compressed));
			}
		}
		double total = header_ + plain + others;
		if (m != 0) {
			// A loop has a single 1. The bits for the places of the 1s are concave in
			// their number, so however many loops there are, each saves at most what
			// they save on average when there are as many as possible.
			const std::uint64_t loops = std::min(k * most, m);
			// With a single vertex left, all edges are loops.
			const std::uint64_t ones = std::min(n, std::uint64_t{2}) * m;
			const std::uint64_t fewest = std::min(ones, 2 * m - loops);
			const double places = codes::lg_binomial(n * m, ones);
			if (loops != 0) {
				const double fewer = codes::lg_binomial(n * m, fewest);
				saved = std::max(saved, (places - fewer) / static_cast<double>(loops));
			}
			// The ways to write the number of 1s never take less for a larger one.
			const std::uint64_t value =
			    codes::count_value(config_.count_code, fewest, n, m);
			total +=
			    static_cast<double>(codes::integer_length(config_.integer_code, value));
			total += places;
		}
		out.base.push_back(total);
	}
	out.end = lg(p, theoretical_);
	out.loop = lg(pairs_of(p), theoretical_) - saved;
	return out;
}

bool Bound::allows(int p, int q, const std::vector<int>& rows, bool larger) {
	Instances all{rows, at(p), {}, {}, {}};
	for (auto row = rows.begin(); row != rows.end(); row += p) {
		int degrees = 0;
		int inside = 0;
		for (auto v = row; v != row + p; ++v) {
			const std::vector<int>& near = near_[at(*v)];
			degrees += static_cast<int>(near.size());
			inside += static_cast<int>(
			    std::count_if(row, v, [&](int u) { return contains(near, u); }));
		}
		all.degrees.push_back(degrees);
		all.inside.push_back(inside);
	}
	for (int q2 = q + (larger ? 1 : 0); q2 <= max_size_; ++q2) {
		for (int p2 = p; p2 <= std::min(p + q2 - q, q2 + 1); ++p2) {
			if (q2 <= pairs_of(p2) && may_reach(p2, q2, p2 - p, all)) {
				return true;
			}
		}
	}
	return false;
}

// The same for the patterns with p vertices, of which so many were added, and q edges.
bool Bound::may_reach(int p, int q, int added, Instances& all) {
	itgm::detail::poll_interrupt();
	const Costs& costs = costs_of(p, q);
	const std::vector<int>& inner = inner_[at(p)];
	std::vector<double> weights;
	std::vector<std::size_t> kept;
	for (std::size_t i = 0; i < all.size(); ++i) {
		// How many edges the grown instance can have inside: the cost is linear in this
		// number, so it is smallest at one of its limits.
		int least = all.inside[i];
		int most = least;
		if (added != 0) {
			least = std::max(q, least);
			most = std::numeric_limits<int>::max();
			for (std::size_t x = 0; x < all.p; ++x) {
				most = std::min(most, inner[at(all.rows[i * all.p + x])]);
			}
		}
		if (most >= q) {
			const auto cost = [&](int inside) {
				return costs.end * (all.degrees[i] - 2 * inside) +
				       costs.loop * (inside - q);
			};
			weights.push_back(std::min(cost(most), cost(least)));
			kept.push_back(i);
		}
	}
	Left left;
	for (std::size_t k = 1; k < costs.base.size() && k <= weights.size(); ++k) {
		const std::size_t more = std::min(k * at(added), lowest_.size() - 1);
		left.emplace_back(k, threshold_ + slack - costs.base[k] -
		                         costs.end * lowest_[more]);
	}
	keep_affordable(left, weights);
	if (left.empty()) {
		return false;
	}
	if (all.hubs.empty()) {
		all.hubs = hubs(all.rows, all.p, static_cast<int>(num_vertices_));
	}
	// Disjoint instances have different hubs, and different vertices at each place.
	const double none = std::numeric_limits<double>::infinity();
	std::vector<double> lightest(near_.size(), none);
	std::vector<double> of_groups;
	for (std::size_t x = 0; x <= all.p; ++x) {
		const auto group = [&](std::size_t j) {
			const std::size_t i = kept[j];
			return at(x == 0 ? all.hubs[i] : all.rows[i * all.p + x - 1]);
		};
		for (std::size_t j = 0; j < kept.size(); ++j) {
			lightest[group(j)] = std::min(lightest[group(j)], weights[j]);
		}
		of_groups.clear();
		for (std::size_t j = 0; j < kept.size(); ++j) {
			double& weight = lightest[group(j)];
			if (weight < none) {
				of_groups.push_back(weight);
				weight = none;
			}
		}
		keep_affordable(left, of_groups);
		if (left.empty()) {
			return false;
		}
	}
	return true;
}

} // namespace itgm::mining

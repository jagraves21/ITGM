#include "itgm/compression/detail/rewrite.hpp"

#include <algorithm>
#include <set>

#include "itgm/compression/header.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression::detail {

namespace {

using itgm::detail::make_set;
using itgm::detail::set_difference;

const IntSet& vertex_labels(const Graph& g, int v) {
	return g.vertex_labels()[static_cast<std::size_t>(v)];
}

// Drops loops the type forbids; in a simple type, merges identical edges. Returns
// whether two of the edges left are still parallel (with different labels), which
// makes the compressed graph a multigraph.
bool collapse(std::vector<Edge>& edges, const GraphType& t) {
	if (!t.loops) {
		edges.erase(std::remove_if(edges.begin(), edges.end(),
		                           [](const Edge& e) { return e.is_loop(); }),
		            edges.end());
	}
	if (t.multi) {
		return false;
	}
	std::set<Edge> seen;
	std::vector<Edge> kept;
	for (Edge& e : edges) {
		if (seen.insert(e).second) {
			kept.push_back(std::move(e));
		}
	}
	edges = std::move(kept);
	return std::adjacent_find(seen.begin(), seen.end(),
	                          [](const Edge& a, const Edge& b) {
		                          return same_endpoints(a, b);
	                          }) != seen.end();
}

} // namespace

namespace {

// Whether arrays the size of the data pay off for this many instances. A hash table
// entry costs about as much as filling some dozens of array entries.
bool dense(const Graph& data, const Scheme& scheme, std::size_t uses) {
	const auto size = static_cast<std::size_t>(data.num_vertices()) + data.num_edges();
	const auto each = static_cast<std::size_t>(scheme.pattern.num_vertices()) +
	                  scheme.pattern.num_edges();
	return uses >= size / (64 * each);
}

} // namespace

Rewriter::Rewriter(const Graph& data, const Scheme& scheme, std::size_t uses)
    : data_(data), scheme_(scheme), inst_(static_cast<std::size_t>(data.num_vertices()),
	                                      -1, dense(data, scheme, uses)),
      port_(static_cast<std::size_t>(data.num_vertices()), -1,
	        dense(data, scheme, uses)),
      edge_(data.num_edges(), {-1, -1}, dense(data, scheme, uses)),
      seen_(data.num_edges(), 0, dense(data, scheme, uses)) {}

IntSet Rewriter::image(const IntSet& vertices) const {
	IntSet out;
	out.reserve(vertices.size());
	for (int v : vertices) {
		const int i = instance_of(v);
		out.push_back(i < 0 ? v : data_.num_vertices() + i);
	}
	make_set(out);
	return out;
}

End Rewriter::end(const IntSet& vertices) const {
	std::map<int, IntSet> groups;
	for (int v : vertices) {
		const int i = instance_of(v);
		if (i >= 0) {
			groups[data_.num_vertices() + i].push_back(port_of(v));
		}
	}
	End out;
	for (auto& [v, ports] : groups) {
		make_set(ports);
		out.emplace_back(v, std::move(ports));
	}
	return out;
}

Rewrite Rewriter::operator()(const std::vector<Instance>& instances) {
	return (*this)(instances.data(), instances.size());
}

Rewrite Rewriter::operator()(const Instance* instances, std::size_t count) {
	Rewrite out;
	for (std::size_t i = 0; i < count; ++i) {
		const Instance& x = instances[i];
		for (std::size_t j = 0; j < x.vertices.size(); ++j) {
			const int v = x.vertices[j];
			inst_.set(v, static_cast<int>(i));
			port_.set(v, static_cast<int>(j));
			for (int e : data_.incident_edges(v)) {
				if (!seen_[e]) {
					seen_.set(e, 1);
					out.touched.push_back(e);
				}
			}
		}
		for (std::size_t j = 0; j < x.edges.size(); ++j) {
			edge_.set(x.edges[j], {static_cast<int>(i), static_cast<int>(j)});
		}
	}
	std::sort(out.touched.begin(), out.touched.end());

	if (scheme_.mode == Mode::lossless_ports) {
		with_ports(out, instances, count);
	} else {
		plain(out, instances, count);
	}

	for (int e : out.touched) {
		seen_.clear(e);
	}
	for (std::size_t i = 0; i < count; ++i) {
		for (int v : instances[i].vertices) {
			inst_.clear(v);
			port_.clear(v);
		}
		for (int e : instances[i].edges) {
			edge_.clear(e);
		}
	}
	return out;
}

void Rewriter::plain(Rewrite& out, const Instance* instances, std::size_t count) const {
	const Graph& pattern = scheme_.pattern;
	const bool lossless = scheme_.mode == Mode::lossless;
	const auto p = static_cast<std::size_t>(pattern.num_vertices());
	auto extra = [&](int i, std::size_t element, IntSet more) {
		auto& sets = out.extra[i];
		sets.resize(p + pattern.num_edges());
		sets[element] = std::move(more);
	};
	for (int e : out.touched) {
		const Edge& edge = data_.edges()[static_cast<std::size_t>(e)];
		const auto [i, j] = edge_[e];
		if (i >= 0) {
			if (lossless && scheme_.multi_labeled(edge.part())) {
				const auto k = static_cast<std::size_t>(j);
				IntSet more =
				    set_difference(edge.labels(), pattern.edges()[k].labels());
				if (!more.empty()) {
					extra(i, p + k, std::move(more));
				}
			}
			continue;
		}
		if (edge.is_directed()) {
			out.edges.push_back(
			    Edge::directed(image(edge.tail()), image(edge.head()), edge.labels()));
			if (lossless) {
				out.ends.push_back({end(edge.tail()), end(edge.head())});
			}
		} else {
			out.edges.push_back(
			    Edge::undirected(image(edge.vertices()), edge.labels()));
			if (lossless) {
				out.ends.push_back({end(edge.vertices())});
			}
		}
	}
	if (lossless && scheme_.multi_labeled(Part::vertex)) {
		for (std::size_t i = 0; i < count; ++i) {
			for (std::size_t x = 0; x < p; ++x) {
				IntSet more =
				    set_difference(vertex_labels(data_, instances[i].vertices[x]),
					               pattern.vertex_labels()[x]);
				if (!more.empty()) {
					extra(static_cast<int>(i), x, std::move(more));
				}
			}
		}
	}
	if (scheme_.mode == Mode::collapsing) {
		out.parallel = collapse(out.edges, scheme_.data_type);
	}
}

GraphType result_type(const Scheme& scheme, const Rewrite& rw) {
	GraphType t = scheme.compressed_type;
	t.multi = t.multi || rw.parallel;
	return t;
}

Scheme prepare(const Graph& data, const Graph& pattern,
               const std::vector<Instance>& instances, Mode mode,
               const std::optional<GraphType>& graph_type, bool check) {
	const GraphType t = graph_type ? *graph_type : data.minimal_type();
	if (graph_type) {
		try {
			data.validate(t);
		} catch (const GraphTypeError& exc) {
			throw CompressionError(std::string("the data does not fit graph_type: ") +
			                       exc.what());
		}
	}
	if (check) {
		check_pattern(pattern, data, t);
		check_instances(data, pattern, instances, t);
	} else {
		check_shapes(data, pattern, instances);
	}
	return Scheme(pattern, t, data.alphabets(), mode, content_type(data, t));
}

} // namespace itgm::compression::detail

#include "itgm/compression/decompress.hpp"

#include <string>

#include "itgm/compression/detail/rewrite.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

namespace {

using itgm::detail::set_union;

Graph rebuild(const Graph& graph, const Attachments& attachments,
              const Scheme& scheme) {
	const Graph& pattern = scheme.pattern;
	const int p = pattern.num_vertices();
	const std::vector<int> lams = detail::lam_vertices(graph, scheme);
	const auto n = static_cast<std::size_t>(graph.num_vertices());
	std::vector<char> is_lam(n, 0);
	for (int v : lams) {
		is_lam[static_cast<std::size_t>(v)] = 1;
	}
	for (const auto& item : attachments.extra) {
		if (!itgm::detail::contains(lams, item.first)) {
			throw CompressionError("extra labels for vertex " +
			                       std::to_string(item.first) + ", not a \xCE\x9B");
		}
	}

	// The new number of a vertex, or of an instance's first vertex.
	std::vector<int> start(n);
	std::vector<IntSet> vertex_labels;
	for (std::size_t v = 0; v < n; ++v) {
		if (!is_lam[v]) {
			start[v] = static_cast<int>(vertex_labels.size());
			vertex_labels.push_back(
			    scheme.unview_vertex_labels(graph.vertex_labels()[v]));
		}
	}
	std::vector<Edge> edges;
	const auto shift = [](IntSet vertices, int by) {
		for (int& v : vertices) {
			v += by;
		}
		return vertices;
	};
	for (int v : lams) {
		const int base = static_cast<int>(vertex_labels.size());
		start[static_cast<std::size_t>(v)] = base;
		const auto more = attachments.extra.find(v);
		const auto labels = [&](const IntSet& own, std::size_t element) {
			return more == attachments.extra.end()
			           ? own
					   : set_union(own, more->second.at(element));
		};
		for (std::size_t x = 0; x < pattern.vertex_labels().size(); ++x) {
			vertex_labels.push_back(labels(pattern.vertex_labels()[x], x));
		}
		for (std::size_t k = 0; k < pattern.num_edges(); ++k) {
			const Edge& h = pattern.edges()[k];
			const IntSet with = labels(h.labels(), static_cast<std::size_t>(p) + k);
			edges.push_back(
			    h.is_directed()
			        ? Edge::directed(shift(h.tail(), base), shift(h.head(), base), with)
					: Edge::undirected(shift(h.vertices(), base), with));
		}
	}

	const auto expand = [&](const IntSet& vertices, const End& end) {
		IntSet named, wanted;
		for (const auto& at : end) {
			named.push_back(at.first);
		}
		itgm::detail::make_set(named);
		for (int v : vertices) {
			if (is_lam[static_cast<std::size_t>(v)]) {
				wanted.push_back(v);
			}
		}
		if (named != wanted) {
			throw CompressionError("an edge's attachments do not name exactly its "
			                       "\xCE\x9B vertices");
		}
		IntSet out;
		for (int v : vertices) {
			if (!is_lam[static_cast<std::size_t>(v)]) {
				out.push_back(start[static_cast<std::size_t>(v)]);
			}
		}
		for (const auto& [v, ports] : end) {
			if (ports.empty() || ports.front() < 0 || ports.back() >= p) {
				throw CompressionError("bad pattern vertices " +
				                       itgm::detail::set_repr(ports));
			}
			for (int x : ports) {
				out.push_back(start[static_cast<std::size_t>(v)] + x);
			}
		}
		return out;
	};
	for (std::size_t j = 0; j < graph.num_edges(); ++j) {
		const Edge& e = graph.edges()[j];
		const std::vector<End>& sides = attachments.ends[j];
		if (e.is_directed()) {
			if (sides.size() != 2) {
				throw CompressionError(
				    "a directed edge needs a tail end and a head end");
			}
			edges.push_back(Edge::directed(expand(e.tail(), sides[0]),
			                               expand(e.head(), sides[1]), e.labels()));
		} else {
			if (sides.size() != 1) {
				throw CompressionError("an undirected edge needs one end");
			}
			edges.push_back(
			    Edge::undirected(expand(e.vertices(), sides[0]), e.labels()));
		}
	}
	const auto size = static_cast<int>(vertex_labels.size());
	return Graph(size, std::move(edges), std::move(vertex_labels), scheme.alphabets);
}

} // namespace

Graph decompress(const Graph& graph, const std::optional<Attachments>& attachments,
                 const Graph& pattern, const GraphType& data_type,
                 const Alphabets& alphabets, const std::optional<GraphType>& content) {
	const Scheme scheme(pattern, data_type, alphabets,
	                    attachments ? Mode::lossless : Mode::lossless_ports, content);
	if (attachments && attachments->ends.size() != graph.num_edges()) {
		throw CompressionError(std::to_string(attachments->ends.size()) +
		                       " attachments for " + std::to_string(graph.num_edges()) +
		                       " edges");
	}
	try {
		return attachments ? rebuild(graph, *attachments, scheme)
		                   : detail::decompress_ports(graph, scheme);
	} catch (const GraphError& exc) {
		throw CompressionError(std::string("not a lossless compression: ") +
		                       exc.what());
	}
}

} // namespace itgm::compression

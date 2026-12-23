#include "itgm/compression/compress.hpp"

#include <string>

#include "itgm/compression/decompress.hpp"
#include "itgm/compression/detail/rewrite.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

Graph Compressed::decompress() const {
	if (!is_lossless(scheme.mode)) {
		throw CompressionError(std::string(mode_name(scheme.mode)) +
		                       " compression is lossy");
	}
	return compression::decompress(graph, attachments, scheme.pattern, scheme.data_type,
	                               scheme.alphabets, scheme.content);
}

Compressed compress(const Graph& data, const Graph& pattern,
                    const std::vector<Instance>& instances,
                    const CompressOptions& options) {
	Scheme scheme = detail::prepare(data, pattern, instances, options.mode,
	                                options.graph_type, options.check);
	detail::Rewriter rewriter(data, scheme, instances.size());
	const detail::Rewrite rw = rewriter(instances);
	const auto n = static_cast<std::size_t>(data.num_vertices());
	const std::size_t k = instances.size();

	// The new number of each vertex as the rewritten edges number them.
	std::vector<int> renamed(n + k + static_cast<std::size_t>(rw.bridges), -1);
	std::vector<int> inside(n, -1);
	for (std::size_t i = 0; i < k; ++i) {
		for (int v : instances[i].vertices) {
			inside[static_cast<std::size_t>(v)] = static_cast<int>(i);
		}
	}
	std::vector<IntSet> vertex_labels;
	std::vector<int> order;
	for (std::size_t v = 0; v < n; ++v) {
		if (inside[v] < 0) {
			renamed[v] = static_cast<int>(order.size());
			order.push_back(static_cast<int>(v));
			vertex_labels.push_back(scheme.view_vertex_labels(data.vertex_labels()[v]));
		}
	}
	const int m = static_cast<int>(order.size());
	for (std::size_t i = n; i < renamed.size(); ++i) {
		renamed[i] = m + static_cast<int>(i - n);
	}
	std::vector<int> vertex_map;
	for (std::size_t v = 0; v < n; ++v) {
		vertex_map.push_back(inside[v] < 0 ? renamed[v] : m + inside[v]);
	}
	vertex_labels.insert(vertex_labels.end(), k, IntSet{scheme.lam});
	if (rw.bridges) {
		vertex_labels.insert(vertex_labels.end(), static_cast<std::size_t>(rw.bridges),
		                     IntSet{scheme.ports->bridge});
	}
	for (const Instance& x : instances) {
		order.insert(order.end(), x.vertices.begin(), x.vertices.end());
	}

	const auto map = [&](IntSet vertices) {
		for (int& v : vertices) {
			v = renamed[static_cast<std::size_t>(v)];
		}
		return vertices;
	};
	const auto renumber = [&](const Edge& e, const IntSet& labels) {
		return e.is_directed() ? Edge::directed(map(e.tail()), map(e.head()), labels)
		                       : Edge::undirected(map(e.vertices()), labels);
	};
	std::vector<Edge> edges;
	Attachments attachments;
	auto touched = rw.touched.begin();
	for (std::size_t e = 0; e < data.num_edges(); ++e) {
		if (touched != rw.touched.end() && *touched == static_cast<int>(e)) {
			++touched;
			continue;
		}
		const Edge& edge = data.edges()[e];
		edges.push_back(
		    renumber(edge, scheme.view_edge_labels(edge.part(), edge.labels())));
		attachments.ends.emplace_back(edge.is_directed() ? 2 : 1);
	}
	for (const Edge& edge : rw.edges) {
		edges.push_back(renumber(edge, edge.labels()));
	}
	const bool attached = scheme.mode == Mode::lossless;
	if (attached) {
		for (std::vector<End> sides : rw.ends) {
			for (End& side : sides) {
				for (auto& at : side) {
					at.first = renamed[static_cast<std::size_t>(at.first)];
				}
			}
			attachments.ends.push_back(std::move(sides));
		}
		for (const auto& [i, sets] : rw.extra) {
			attachments.extra.emplace(m + i, sets);
		}
	}

	const auto size = static_cast<int>(vertex_labels.size());
	Graph graph(size, std::move(edges), std::move(vertex_labels),
	            scheme.compressed_alphabets);
	const GraphType type = detail::result_type(scheme, rw);
	return Compressed{std::move(graph),
	                  type,
	                  std::move(scheme),
	                  attached ? std::optional<Attachments>(std::move(attachments))
	                           : std::nullopt,
	                  std::move(vertex_map),
	                  std::move(order)};
}

} // namespace itgm::compression

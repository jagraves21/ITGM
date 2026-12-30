#include "itgad/extra.hpp"

#include <algorithm>
#include <map>
#include <optional>
#include <unordered_map>

#include "itgm/interrupt.hpp"

#include "itgad/detail/key.hpp"

namespace itgad {

namespace {

using itgm::Edge;
using itgm::Graph;
using itgm::IntSet;
using itgm::compression::Instance;

// The roles of itgm::edge_ends.
constexpr int tail = 1, head = 2, both = 3;

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

// The norm with the extra edge, and the new vertices after its own.
Graph extended(const Graph& norm, const Graph& data, const Attachment& a) {
	std::vector<std::pair<int, int>> ends = a.inside;
	std::vector<IntSet> labels = norm.vertex_labels();
	for (const auto& [role, set] : a.outside) {
		ends.emplace_back(static_cast<int>(labels.size()), role);
		labels.push_back(set);
	}
	IntSet minus, plus;
	for (const auto& [x, role] : ends) {
		if (role == tail || role == both) {
			minus.push_back(x);
		}
		if (role == head || role == both || !a.directed) {
			plus.push_back(x);
		}
	}
	std::vector<Edge> edges = norm.edges();
	edges.push_back(a.directed ? Edge::directed(minus, plus, a.labels)
	                           : Edge::undirected(plus, a.labels));
	const int n = static_cast<int>(labels.size());
	return Graph(n, std::move(edges), std::move(labels), data.alphabets());
}

bool before(const Instance& a, const Instance& b) {
	return std::tie(a.vertices, a.edges) < std::tie(b.vertices, b.edges);
}

} // namespace

Attachment attachment_of(const Graph& data, const std::vector<int>& vertices,
                         int extra) {
	const Edge& edge = data.edges()[at(extra)];
	Attachment out;
	out.directed = edge.is_directed();
	out.labels = edge.labels();
	for (const auto& [v, role] : itgm::edge_ends(edge)) {
		const auto x = std::find(vertices.begin(), vertices.end(), v);
		if (x != vertices.end()) {
			out.inside.emplace_back(static_cast<int>(x - vertices.begin()), role);
		} else {
			out.outside.emplace_back(role, data.vertex_labels()[at(v)]);
		}
	}
	std::sort(out.inside.begin(), out.inside.end());
	std::sort(out.outside.begin(), out.outside.end());
	return out;
}

std::vector<ExtraEdge> extra_edges(const Graph& data, const Graph& norm,
                                   const std::vector<Instance>& instances,
                                   bool overlap) {
	std::vector<bool> normal(data.num_edges());
	if (!overlap) {
		for (const Instance& x : instances) {
			for (int e : x.edges) {
				normal[at(e)] = true;
			}
		}
	}
	// Each shape is numbered as it comes. std::map keeps its keys in place.
	std::map<detail::Key, std::size_t> shapes;
	std::vector<const detail::Key*> keys;
	std::map<Attachment, std::size_t> shape_of;
	// For each extra edge, its shapes and the first instance that gives each.
	std::unordered_map<int, std::map<std::size_t, const Instance*>> ways;
	std::vector<int> near;
	for (const Instance& x : instances) {
		near.clear();
		for (int v : x.vertices) {
			const auto& edges = data.incident_edges(v);
			near.insert(near.end(), edges.begin(), edges.end());
		}
		std::sort(near.begin(), near.end());
		near.erase(std::unique(near.begin(), near.end()), near.end());
		for (int e : near) {
			itgm::detail::poll_interrupt();
			if (normal[at(e)] ||
			    std::find(x.edges.begin(), x.edges.end(), e) != x.edges.end()) {
				continue;
			}
			Attachment a = attachment_of(data, x.vertices, e);
			auto known = shape_of.find(a);
			if (known == shape_of.end()) {
				const auto [shape, added] = shapes.emplace(
				    detail::graph_key(extended(norm, data, a)), shapes.size());
				if (added) {
					keys.push_back(&shape->first);
				}
				known = shape_of.emplace(std::move(a), shape->second).first;
			}
			const auto [first, added] = ways[e].emplace(known->second, &x);
			if (!added && before(x, *first->second)) {
				first->second = &x;
			}
		}
	}
	std::vector<std::size_t> count(keys.size());
	for (const auto& of_edge : ways) {
		for (const auto& way : of_edge.second) {
			++count[way.first];
		}
	}
	std::vector<ExtraEdge> out;
	out.reserve(ways.size());
	for (const auto& [e, of_edge] : ways) {
		const auto& [shape, instance] = *std::min_element(
		    of_edge.begin(), of_edge.end(), [&](const auto& a, const auto& b) {
			    if (count[a.first] != count[b.first]) {
				    return count[a.first] > count[b.first];
			    }
			    return *keys[a.first] < *keys[b.first];
		    });
		out.push_back({instance->vertices, instance->edges, e, count[shape]});
	}
	std::sort(out.begin(), out.end(), [](const ExtraEdge& a, const ExtraEdge& b) {
		return std::tie(a.vertices, a.edges, a.extra) <
		       std::tie(b.vertices, b.edges, b.extra);
	});
	return out;
}

} // namespace itgad

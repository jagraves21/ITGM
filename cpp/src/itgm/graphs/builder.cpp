#include "itgm/graphs/builder.hpp"

#include "itgm/errors.hpp"

namespace itgm {

GraphBuilder GraphBuilder::from_graph(const Graph& g) {
	GraphBuilder b(g.alphabets());
	b.vertex_labels_ = g.vertex_labels();
	b.edges_ = g.edges();
	return b;
}

void GraphBuilder::check_vertices(const IntSet& vertices) const {
	const int n = num_vertices();
	for (int v : vertices) {
		if (v >= n) {
			throw GraphError("vertex " + std::to_string(v) +
			                 " does not exist; there are " + std::to_string(n) +
			                 " vertices");
		}
	}
}

void GraphBuilder::check_edge(int e) const {
	if (e < 0 || e >= num_edges()) {
		throw GraphError("no edge " + std::to_string(e) + "; there are " +
		                 std::to_string(num_edges()) + " edges");
	}
}

int GraphBuilder::add_vertex(std::vector<int> labels) {
	vertex_labels_.push_back(make_int_set(std::move(labels), "vertex labels"));
	return num_vertices() - 1;
}

int GraphBuilder::add_vertices(int count, std::vector<int> labels) {
	if (count < 0) {
		throw GraphError("count must be an int >= 0, got " + std::to_string(count));
	}
	const int start = num_vertices();
	IntSet s = make_int_set(std::move(labels), "vertex labels");
	vertex_labels_.insert(vertex_labels_.end(), static_cast<std::size_t>(count), s);
	return start;
}

int GraphBuilder::add_edge(std::vector<int> vertices, std::vector<int> labels) {
	return add(Edge::undirected(std::move(vertices), std::move(labels)));
}

int GraphBuilder::add_arc(std::vector<int> tail, std::vector<int> head,
                          std::vector<int> labels) {
	return add(Edge::directed(std::move(tail), std::move(head), std::move(labels)));
}

int GraphBuilder::add(const Edge& e) {
	check_vertices(e.all_vertices());
	edges_.push_back(e);
	return num_edges() - 1;
}

void GraphBuilder::set_vertex_labels(int v, std::vector<int> labels) {
	if (v < 0 || v >= num_vertices()) {
		throw GraphError("no vertex " + std::to_string(v));
	}
	vertex_labels_[static_cast<std::size_t>(v)] =
	    make_int_set(std::move(labels), "vertex labels");
}

void GraphBuilder::set_edge_labels(int e, std::vector<int> labels) {
	check_edge(e);
	auto& edge = edges_[static_cast<std::size_t>(e)];
	edge = edge.with_labels(std::move(labels));
}

void GraphBuilder::remove_edge(int e) {
	check_edge(e);
	edges_.erase(edges_.begin() + e);
}

Graph GraphBuilder::build() const {
	return Graph(num_vertices(), edges_, vertex_labels_, alphabets_);
}

} // namespace itgm

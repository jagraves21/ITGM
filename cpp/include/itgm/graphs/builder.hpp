// itgm/graphs/builder.hpp -- a mutable workspace for building or changing a Graph.
#pragma once

#include <optional>
#include <vector>

#include "itgm/graphs/graph.hpp"

namespace itgm {

// Changes happen in place; build() makes one immutable Graph at the end.
class GraphBuilder {
public:
	explicit GraphBuilder(std::optional<Alphabets> alphabets = std::nullopt)
	    : alphabets_(alphabets) {}

	// Starts from a copy of g, keeping its alphabets. Reset alphabets() before
	// adding labels outside them.
	static GraphBuilder from_graph(const Graph& g);

	// The alphabets build() uses; nullopt infers them from the labels.
	const std::optional<Alphabets>& alphabets() const {
		return alphabets_;
	}
	void set_alphabets(std::optional<Alphabets> alphabets) {
		alphabets_ = alphabets;
	}

	int num_vertices() const {
		return static_cast<int>(vertex_labels_.size());
	}
	int num_edges() const {
		return static_cast<int>(edges_.size());
	}

	// Adds a vertex and returns its index.
	int add_vertex(std::vector<int> labels = {});
	// Adds count vertices, all with the same labels; returns the first index.
	int add_vertices(int count, std::vector<int> labels = {});
	// Adds an undirected edge and returns its index.
	int add_edge(std::vector<int> vertices, std::vector<int> labels = {});
	// Adds a directed edge from tail to head and returns its index.
	int add_arc(std::vector<int> tail, std::vector<int> head,
	            std::vector<int> labels = {});
	// Adds an edge built elsewhere and returns its index.
	int add(const Edge& e);
	void set_vertex_labels(int v, std::vector<int> labels);
	void set_edge_labels(int e, std::vector<int> labels);
	// Removes edge e; later edges move down by one index.
	void remove_edge(int e);

	// The graph built so far, validated.
	Graph build() const;

private:
	void check_vertices(const IntSet& vertices) const;
	void check_edge(int e) const;

	std::optional<Alphabets> alphabets_;
	std::vector<IntSet> vertex_labels_;
	std::vector<Edge> edges_;
};

} // namespace itgm

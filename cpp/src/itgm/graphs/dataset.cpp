#include "itgm/graphs/dataset.hpp"

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm {

Dataset::Dataset(Graph graph, LabelMaps label_maps)
    : graphs_{std::move(graph)}, is_single_(true), label_maps_(std::move(label_maps)) {
	check();
}

Dataset::Dataset(std::vector<Graph> graphs, LabelMaps label_maps)
    : graphs_(std::move(graphs)), is_single_(false),
      label_maps_(std::move(label_maps)) {
	check();
}

void Dataset::check() {
	if (graphs_.empty()) {
		throw GraphError("a dataset needs at least one graph");
	}
	const Alphabets& a = graphs_.front().alphabets();
	for (std::size_t i = 0; i < graphs_.size(); ++i) {
		if (graphs_[i].alphabets() != a) {
			throw GraphError("graph " + std::to_string(i) + " has alphabets " +
			                 graphs_[i].alphabets().repr() + ", but graph 0 has " +
			                 a.repr());
		}
	}
	for (Part part : parts) {
		const LabelMap* m = label_maps_.get(part);
		if (m && m->size() < static_cast<std::size_t>(a.size(part))) {
			throw GraphError(std::string("the ") + part_name(part) + " label map has " +
			                 std::to_string(m->size()) +
			                 " names, but the alphabet has " +
			                 std::to_string(a.size(part)) + " labels");
		}
	}
}

GraphType Dataset::minimal_type() const {
	bool any = false;
	Directedness d = Directedness::undirected;
	for (const auto& g : graphs_) {
		if (g.edges().empty()) {
			continue;
		}
		d = any ? directedness_or(d, g.minimal_type().directedness)
		        : g.minimal_type().directedness;
		any = true;
	}
	GraphType out;
	for (std::size_t i = 0; i < graphs_.size(); ++i) {
		GraphType t = graphs_[i].minimal_type();
		t.directedness = d;
		out = i ? (out | t) : t;
	}
	return out;
}

void Dataset::validate(const GraphType& t) const {
	for (std::size_t i = 0; i < graphs_.size(); ++i) {
		try {
			graphs_[i].validate(t);
		} catch (const GraphTypeError& exc) {
			throw GraphTypeError("graph " + std::to_string(i) + ": " + exc.what());
		} catch (const GraphError& exc) {
			throw GraphError("graph " + std::to_string(i) + ": " + exc.what());
		}
	}
}

std::vector<Graph> match_labels(const Dataset& data, const Alphabets& alphabets,
                                const LabelMaps& label_maps) {
	const auto renumber = [&](Part part, const IntSet& labels) {
		const LabelMap* mine = data.label_maps().get(part);
		const LabelMap* theirs = label_maps.get(part);
		const std::string kind = part_name(part);
		IntSet out;
		for (int label : labels) {
			int renamed = label;
			if (mine && theirs) {
				const std::string& name = mine->name(label);
				if (!theirs->contains(name)) {
					throw GraphError("no " + kind + " label named " +
					                 detail::py_repr(name) + " in the data");
				}
				renamed = theirs->index(name);
			}
			if (renamed >= alphabets.size(part)) {
				throw GraphError(kind + " label " + std::to_string(label) +
				                 " is outside the data's alphabet of size " +
				                 std::to_string(alphabets.size(part)));
			}
			out.push_back(renamed);
		}
		return make_int_set(std::move(out), "labels");
	};
	std::vector<Graph> graphs;
	for (const Graph& g : data) {
		std::vector<Edge> edges;
		for (const Edge& e : g.edges()) {
			edges.push_back(e.with_labels(renumber(e.part(), e.labels())));
		}
		std::vector<IntSet> vertex_labels;
		for (const IntSet& labels : g.vertex_labels()) {
			vertex_labels.push_back(renumber(Part::vertex, labels));
		}
		graphs.emplace_back(g.num_vertices(), std::move(edges),
		                    std::move(vertex_labels), alphabets);
	}
	return graphs;
}

} // namespace itgm

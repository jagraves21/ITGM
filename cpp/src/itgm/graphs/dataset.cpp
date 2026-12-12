#include "itgm/graphs/dataset.hpp"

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

} // namespace itgm

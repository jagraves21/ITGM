#include "itgad/changes.hpp"

#include <algorithm>
#include <cmath>
#include <sstream>
#include <string>
#include <utility>

#include "itgad/errors.hpp"

namespace itgad {

const char* change_kind_name(ChangeKind kind) {
	switch (kind) {
	case ChangeKind::vertex_label:
		return "vertex-label";
	case ChangeKind::edge_label:
		return "edge-label";
	case ChangeKind::missing_vertex:
		return "missing-vertex";
	case ChangeKind::missing_edge:
		return "missing-edge";
	case ChangeKind::extra_vertex:
		return "extra-vertex";
	default:
		return "extra-edge";
	}
}

void Costs::check() const {
	const std::pair<const char*, double> all[] = {
	    {"vertex_label", vertex_label},     {"edge_label", edge_label},
	    {"missing_vertex", missing_vertex}, {"missing_edge", missing_edge},
	    {"extra_vertex", extra_vertex},     {"extra_edge", extra_edge}};
	for (const auto& [name, value] : all) {
		if (!(value > 0) || !std::isfinite(value)) {
			std::ostringstream message;
			message << "the cost " << name << " must be a number above 0, got "
			        << value;
			throw AnomalyError(message.str());
		}
	}
}

double Costs::of(const std::vector<Change>& changes) const {
	const auto count = [&](ChangeKind kind) {
		return static_cast<double>(
		    std::count_if(changes.begin(), changes.end(),
			              [&](const Change& c) { return c.kind == kind; }));
	};
	return vertex_label * count(ChangeKind::vertex_label) +
	       edge_label * count(ChangeKind::edge_label) +
	       missing_vertex * count(ChangeKind::missing_vertex) +
	       missing_edge * count(ChangeKind::missing_edge) +
	       extra_vertex * count(ChangeKind::extra_vertex) +
	       extra_edge * count(ChangeKind::extra_edge);
}

std::vector<Change> changes_of(const itgm::Graph& data, const itgm::Graph& norm,
                               const itgm::GraphType& data_type,
                               const std::vector<int>& vertices,
                               const std::vector<int>& edges) {
	std::vector<Change> out;
	const auto labels = [&](ChangeKind kind, int x, const itgm::IntSet& have,
	                        const itgm::IntSet& want, itgm::Part part) {
		if (data_type.labeling(part) == itgm::Labeling::multi) {
			for (int label : want) {
				if (!std::binary_search(have.begin(), have.end(), label)) {
					out.push_back({kind, x, label, std::nullopt});
				}
			}
		} else if (want != have) {
			out.push_back({kind, x, want.front(), have.front()});
		}
	};
	for (std::size_t x = 0; x < vertices.size(); ++x) {
		const int number = static_cast<int>(x);
		if (vertices[x] < 0) {
			out.push_back({ChangeKind::missing_vertex, number});
			continue;
		}
		labels(ChangeKind::vertex_label, number,
		       data.vertex_labels()[static_cast<std::size_t>(vertices[x])],
		       norm.vertex_labels()[x], itgm::Part::vertex);
	}
	for (std::size_t k = 0; k < edges.size(); ++k) {
		const int number = static_cast<int>(k);
		if (edges[k] < 0) {
			out.push_back({ChangeKind::missing_edge, number});
			continue;
		}
		const itgm::Edge& h = norm.edges()[k];
		labels(ChangeKind::edge_label, number,
		       data.edges()[static_cast<std::size_t>(edges[k])].labels(), h.labels(),
		       h.part());
	}
	return out;
}

} // namespace itgad

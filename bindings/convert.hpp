// Conversions between plain Python values and the library's types, for the sources of
// itgm._core.
#pragma once

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <cstdint>
#include <optional>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/length.hpp"
#include "itgm/errors.hpp"
#include "itgm/graphs/graph.hpp"

namespace py = pybind11;

namespace itgm_bindings {

using itgm::Alphabets;
using itgm::Edge;
using itgm::Graph;
using itgm::GraphType;
using itgm::codes::CodeConfig;
using itgm::compression::Instance;

using IntList = std::vector<int>;
using EdgeData = std::tuple<std::optional<IntList>, IntList, IntList>;
using AlphabetData = std::tuple<int, int, int>;
using GraphData =
    std::tuple<int, std::vector<EdgeData>, std::vector<IntList>, AlphabetData>;
// (directedness, hyper, multi, loops, vertex, undirected and directed labeling)
using TypeData = std::tuple<std::string, bool, bool, bool, int, int, int>;
// (count code, canonical form, integer code), by name
using ConfigData = std::tuple<std::string, std::string, std::string>;
// (vertices, edges)
using InstanceData = std::pair<IntList, IntList>;

inline Graph make_graph(int num_vertices, const std::vector<EdgeData>& edges,
                        const std::vector<IntList>& vertex_labels,
                        const AlphabetData& alphabets) {
	std::vector<Edge> es;
	es.reserve(edges.size());
	for (const auto& [tail, head, labels] : edges) {
		es.push_back(tail ? Edge::directed(*tail, head, labels)
		                  : Edge::undirected(head, labels));
	}
	std::vector<itgm::IntSet> vl(vertex_labels.begin(), vertex_labels.end());
	const auto& [a, b, c] = alphabets;
	return Graph(num_vertices, std::move(es), std::move(vl), Alphabets(a, b, c));
}

inline IntList to_list(const itgm::IntSet& s) {
	return IntList(s.begin(), s.end());
}

inline GraphData graph_data(const Graph& g) {
	std::vector<EdgeData> edges;
	edges.reserve(g.edges().size());
	for (const Edge& e : g.edges()) {
		if (e.is_directed()) {
			edges.emplace_back(to_list(e.tail()), to_list(e.head()),
			                   to_list(e.labels()));
		} else {
			edges.emplace_back(std::nullopt, to_list(e.vertices()),
			                   to_list(e.labels()));
		}
	}
	std::vector<IntList> vl;
	vl.reserve(g.vertex_labels().size());
	for (const auto& s : g.vertex_labels()) {
		vl.push_back(to_list(s));
	}
	const Alphabets& a = g.alphabets();
	return {g.num_vertices(),
	        std::move(edges),
	        std::move(vl),
	        {a.vertex(), a.undirected(), a.directed()}};
}

inline itgm::Labeling labeling(int value) {
	if (value < 0 || value > 2) {
		throw itgm::GraphError("labeling must be 0, 1 or 2, got " +
		                       std::to_string(value));
	}
	return static_cast<itgm::Labeling>(value);
}

inline GraphType make_type(const TypeData& data) {
	const auto& [directedness, hyper, multi, loops, vl, ul, dl] = data;
	GraphType t;
	if (directedness == "undirected") {
		t.directedness = itgm::Directedness::undirected;
	} else if (directedness == "directed") {
		t.directedness = itgm::Directedness::directed;
	} else if (directedness == "mixed") {
		t.directedness = itgm::Directedness::mixed;
	} else {
		throw itgm::GraphError("unknown directedness " + directedness);
	}
	t.hyper = hyper;
	t.multi = multi;
	t.loops = loops;
	t.vertex_labeling = labeling(vl);
	t.undirected_labeling = labeling(ul);
	t.directed_labeling = labeling(dl);
	return t;
}

inline CodeConfig make_config(const ConfigData& config) {
	const auto& [count, form, integer] = config;
	CodeConfig c;
	c.count_code = itgm::codes::count_code_from_name(count);
	c.canonical_form = itgm::codes::canonical_form_from_name(form);
	c.integer_code = itgm::codes::integer_code_from_name(integer);
	return c;
}

inline itgm::codes::GraphCode make_code(const TypeData& type,
                                        const AlphabetData& alphabets,
                                        const ConfigData& config) {
	const auto& [a, b, d] = alphabets;
	return itgm::codes::GraphCode(make_type(type), Alphabets(a, b, d),
	                              make_config(config));
}

inline std::vector<Instance> make_instances(std::vector<InstanceData>& data) {
	std::vector<Instance> out;
	out.reserve(data.size());
	for (auto& [vertices, edges] : data) {
		out.emplace_back(std::move(vertices), std::move(edges));
	}
	return out;
}

inline py::tuple int_tuple(const IntList& items) {
	py::tuple out(items.size());
	for (std::size_t i = 0; i < items.size(); ++i) {
		out[i] = items[i];
	}
	return out;
}

// Instances as a list of (vertices, edges) pairs of tuples.
inline py::list instance_data(const std::vector<Instance>& instances) {
	py::list out(instances.size());
	for (std::size_t i = 0; i < instances.size(); ++i) {
		out[i] = py::make_tuple(int_tuple(instances[i].vertices),
		                        int_tuple(instances[i].edges));
	}
	return out;
}

// The settings that compressed_length and select_instances share.
template <typename Options>
Options make_options(const std::string& mode, const std::optional<TypeData>& type,
                     const ConfigData& config, bool check) {
	Options o;
	o.mode = itgm::compression::mode_from_name(mode);
	if (type) {
		o.graph_type = make_type(*type);
	}
	o.config = make_config(config);
	o.check = check;
	return o;
}

// A length as an int, or as a float if it is theoretical.
inline py::object length_object(double length, bool theoretical) {
	if (theoretical) {
		return py::float_(length);
	}
	return py::int_(static_cast<std::uint64_t>(length));
}

// Adds the search of itgm.mining to the module.
void bind_mining(py::module_& m);

} // namespace itgm_bindings

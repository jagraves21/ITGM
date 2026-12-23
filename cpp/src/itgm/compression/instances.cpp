#include "itgm/compression/instances.hpp"

#include <algorithm>
#include <unordered_map>

#include "itgm/detail/sets.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

namespace {

void check_ints(const std::vector<int>& values, const char* what) {
	for (int v : values) {
		if (v < 0) {
			throw CompressionError(std::string(what) + " must be ints >= 0, got " +
			                       std::to_string(v));
		}
	}
}

void check_sizes(const Instance& inst, const Graph& pattern, const std::string& name) {
	const auto p = static_cast<std::size_t>(pattern.num_vertices());
	if (inst.vertices.size() != p) {
		throw CompressionError(name + " maps " + std::to_string(inst.vertices.size()) +
		                       " vertices, but the pattern has " + std::to_string(p));
	}
	if (inst.edges.size() != pattern.num_edges()) {
		throw CompressionError(name + " maps " + std::to_string(inst.edges.size()) +
		                       " edges, but the pattern has " +
		                       std::to_string(pattern.num_edges()));
	}
	check_ints(inst.vertices, "instance vertices");
	check_ints(inst.edges, "instance edges");
}

// Whether data is the set of f[x] for x in pattern.
bool is_image(const IntSet& pattern, const std::vector<int>& f, const IntSet& data) {
	IntSet image;
	image.reserve(pattern.size());
	for (int x : pattern) {
		image.push_back(f[static_cast<std::size_t>(x)]);
	}
	itgm::detail::make_set(image);
	return image == data;
}

} // namespace

Instance::Instance(std::vector<int> v, std::vector<int> e)
    : vertices(std::move(v)), edges(std::move(e)) {
	check_ints(vertices, "instance vertices");
	check_ints(edges, "instance edges");
}

std::string Instance::repr() const {
	return "Instance(vertices=[" + itgm::detail::join_ints(vertices, ", ") +
	       "], edges=[" + itgm::detail::join_ints(edges, ", ") + "])";
}

bool detail::labels_fit(const IntSet& data, const IntSet& pattern, Labeling labeling) {
	if (labeling == Labeling::multi) {
		return itgm::detail::is_subset(pattern, data);
	}
	return pattern == data;
}

void check_pattern(const Graph& pattern, const Graph& data,
                   const GraphType& data_type) {
	try {
		pattern.validate(data_type);
	} catch (const GraphTypeError& exc) {
		throw CompressionError(std::string("the pattern does not fit the data type: ") +
		                       exc.what());
	}
	for (Part part : parts) {
		const int used = pattern.alphabets().size(part);
		const int size = data.alphabets().size(part);
		if (used > size) {
			throw CompressionError(std::string("the pattern's ") + part_name(part) +
			                       " alphabet has " + std::to_string(used) +
			                       " labels, but the data's has " +
			                       std::to_string(size));
		}
	}
}

void check_instances(const Graph& data, const Graph& pattern,
                     const std::vector<Instance>& instances,
                     const GraphType& data_type) {
	const auto n = static_cast<std::size_t>(data.num_vertices());
	const auto p = static_cast<std::size_t>(pattern.num_vertices());
	const std::size_t m = data.num_edges();
	std::unordered_map<int, std::size_t> used;
	for (std::size_t i = 0; i < instances.size(); ++i) {
		const Instance& inst = instances[i];
		const std::string name = "instance " + std::to_string(i);
		check_sizes(inst, pattern, name);
		for (std::size_t x = 0; x < p; ++x) {
			const int v = inst.vertices[x];
			const std::string vertex = "vertex " + std::to_string(v);
			if (static_cast<std::size_t>(v) >= n) {
				throw CompressionError(name + ": no " + vertex + " in the data");
			}
			const auto [it, inserted] = used.emplace(v, i);
			if (!inserted) {
				const std::size_t j = it->second;
				throw CompressionError(vertex + " is used by " +
				                       (j != i ? "instances " + std::to_string(j) +
				                                     " and " + std::to_string(i)
				                               : name + " twice"));
			}
			if (!detail::labels_fit(data.vertex_labels()[static_cast<std::size_t>(v)],
			                        pattern.vertex_labels()[x],
			                        data_type.vertex_labeling)) {
				throw CompressionError(name + ": " + vertex +
				                       " does not match the labels of pattern vertex " +
				                       std::to_string(x));
			}
		}
		std::vector<int> edges = inst.edges;
		itgm::detail::make_set(edges);
		if (edges.size() != inst.edges.size()) {
			throw CompressionError(name + " uses an edge twice");
		}
		for (std::size_t k = 0; k < inst.edges.size(); ++k) {
			const int e = inst.edges[k];
			const std::string edge = "edge " + std::to_string(e);
			if (static_cast<std::size_t>(e) >= m) {
				throw CompressionError(name + ": no " + edge + " in the data");
			}
			const Edge& h = pattern.edges()[k];
			const Edge& d = data.edges()[static_cast<std::size_t>(e)];
			if (h.is_directed() != d.is_directed() ||
			    !is_image(h.minus(), inst.vertices, d.minus()) ||
			    !is_image(h.plus(), inst.vertices, d.plus())) {
				throw CompressionError(name + ": " + edge +
				                       " is not the image of pattern edge " +
				                       std::to_string(k));
			}
			if (!detail::labels_fit(d.labels(), h.labels(),
			                        data_type.labeling(h.part()))) {
				throw CompressionError(name + ": " + edge +
				                       " does not match the labels of pattern edge " +
				                       std::to_string(k));
			}
		}
	}
}

void check_shapes(const Graph& data, const Graph& pattern,
                  const std::vector<Instance>& instances) {
	const int n = data.num_vertices();
	const std::size_t m = data.num_edges();
	for (std::size_t i = 0; i < instances.size(); ++i) {
		const Instance& inst = instances[i];
		const std::string name = "instance " + std::to_string(i);
		check_sizes(inst, pattern, name);
		for (int v : inst.vertices) {
			if (v >= n) {
				throw CompressionError(name + ": no vertex " + std::to_string(v) +
				                       " in the data");
			}
		}
		for (int e : inst.edges) {
			if (static_cast<std::size_t>(e) >= m) {
				throw CompressionError(name + ": no edge " + std::to_string(e) +
				                       " in the data");
			}
		}
	}
}

} // namespace itgm::compression

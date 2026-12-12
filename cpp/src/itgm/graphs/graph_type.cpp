#include "itgm/graphs/graph_type.hpp"

#include <algorithm>

#include "itgm/errors.hpp"

namespace itgm {

const char* directedness_name(Directedness d) {
	switch (d) {
	case Directedness::undirected:
		return "undirected";
	case Directedness::directed:
		return "directed";
	case Directedness::mixed:
		return "mixed";
	}
	return "?";
}

bool directedness_le(Directedness a, Directedness b) {
	return a == b || b == Directedness::mixed;
}

Directedness directedness_or(Directedness a, Directedness b) {
	return a == b ? a : Directedness::mixed;
}

const char* labeling_name(Labeling l) {
	switch (l) {
	case Labeling::none:
		return "NONE";
	case Labeling::single:
		return "SINGLE";
	case Labeling::multi:
		return "MULTI";
	}
	return "?";
}

bool labeling_fits(Labeling l, std::size_t num_labels) {
	switch (l) {
	case Labeling::none:
		return num_labels == 0;
	case Labeling::single:
		return num_labels == 1;
	case Labeling::multi:
		return num_labels >= 1;
	}
	return false;
}

Labeling labeling_of_sizes(const std::vector<std::size_t>& sizes) {
	if (sizes.empty()) {
		return Labeling::none;
	}
	const auto [lo, hi] = std::minmax_element(sizes.begin(), sizes.end());
	if (*hi == 0) {
		return Labeling::none;
	}
	if (*lo == 0) {
		throw GraphError("some elements are labeled and others are not");
	}
	return *hi == 1 ? Labeling::single : Labeling::multi;
}

GraphType GraphType::general() {
	return GraphType{Directedness::mixed, true,           true, true, Labeling::multi,
	                 Labeling::multi,     Labeling::multi};
}

Labeling GraphType::labeling(Part part) const {
	switch (part) {
	case Part::vertex:
		return vertex_labeling;
	case Part::undirected:
		return undirected_labeling;
	case Part::directed:
		return directed_labeling;
	}
	return Labeling::none;
}

void GraphType::set_labeling(Part part, Labeling l) {
	switch (part) {
	case Part::vertex:
		vertex_labeling = l;
		break;
	case Part::undirected:
		undirected_labeling = l;
		break;
	case Part::directed:
		directed_labeling = l;
		break;
	}
}

namespace {

std::string bool_repr(bool b) {
	return b ? "True" : "False";
}

std::string labeling_repr(Labeling l) {
	return std::string("<Labeling.") + labeling_name(l) + ": " +
	       std::to_string(static_cast<int>(l)) + ">";
}

std::string directedness_repr(Directedness d) {
	std::string name = directedness_name(d);
	std::string upper = name;
	std::transform(upper.begin(), upper.end(), upper.begin(),
	               [](unsigned char c) { return static_cast<char>(c - 32); });
	return "<Directedness." + upper + ": '" + name + "'>";
}

} // namespace

std::string GraphType::repr() const {
	return "GraphType(directedness=" + directedness_repr(directedness) +
	       ", hyper=" + bool_repr(hyper) + ", multi=" + bool_repr(multi) +
	       ", loops=" + bool_repr(loops) +
	       ", vertex_labeling=" + labeling_repr(vertex_labeling) +
	       ", undirected_labeling=" + labeling_repr(undirected_labeling) +
	       ", directed_labeling=" + labeling_repr(directed_labeling) + ")";
}

bool operator==(const GraphType& a, const GraphType& b) {
	return a.directedness == b.directedness && a.hyper == b.hyper &&
	       a.multi == b.multi && a.loops == b.loops &&
	       a.vertex_labeling == b.vertex_labeling &&
	       a.undirected_labeling == b.undirected_labeling &&
	       a.directed_labeling == b.directed_labeling;
}

bool operator<=(const GraphType& a, const GraphType& b) {
	return directedness_le(a.directedness, b.directedness) && a.hyper <= b.hyper &&
	       a.multi <= b.multi && a.loops <= b.loops &&
	       a.vertex_labeling <= b.vertex_labeling &&
	       a.undirected_labeling <= b.undirected_labeling &&
	       a.directed_labeling <= b.directed_labeling;
}

GraphType operator|(const GraphType& a, const GraphType& b) {
	return GraphType{directedness_or(a.directedness, b.directedness),
	                 a.hyper || b.hyper,
	                 a.multi || b.multi,
	                 a.loops || b.loops,
	                 std::max(a.vertex_labeling, b.vertex_labeling),
	                 std::max(a.undirected_labeling, b.undirected_labeling),
	                 std::max(a.directed_labeling, b.directed_labeling)};
}

} // namespace itgm

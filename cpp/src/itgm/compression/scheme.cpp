#include "itgm/compression/scheme.hpp"

#include <algorithm>
#include <vector>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

const char* mode_name(Mode mode) {
	switch (mode) {
	case Mode::collapsing:
		return "collapsing";
	case Mode::non_collapsing:
		return "non-collapsing";
	case Mode::lossless:
		return "lossless";
	case Mode::lossless_ports:
		return "lossless-ports";
	}
	return "";
}

Mode mode_from_name(const std::string& name) {
	std::vector<std::string> names;
	for (Mode mode : modes) {
		if (name == mode_name(mode)) {
			return mode;
		}
		names.push_back(itgm::detail::py_repr(mode_name(mode)));
	}
	throw CompressionError("unknown compression mode " + itgm::detail::py_repr(name) +
	                       "; expected one of " + itgm::detail::join(names, ", "));
}

Scheme::Scheme(Graph h, const GraphType& t, const Alphabets& a, Mode m,
               const std::optional<GraphType>& c)
    : data_type(t), alphabets(a), pattern(std::move(h)), mode(m), content(c ? *c : t),
      lam(t.vertex_labeling == Labeling::none ? std::max(1, a.vertex()) : a.vertex()),
      compressed_type(t) {
	compressed_type.vertex_labeling = std::max(t.vertex_labeling, Labeling::single);
	if (mode != Mode::collapsing) {
		compressed_type.multi = true;
		compressed_type.loops = true;
	}
	if (mode == Mode::lossless_ports) {
		ports = PortLayout::of(t, content, a, pattern, lam);
		compressed_alphabets = ports->alphabets;
		compressed_type = PortLayout::compressed_type(compressed_type);
	} else {
		compressed_alphabets = Alphabets(lam + 1, a.undirected(), a.directed());
	}
}

IntSet Scheme::view_vertex_labels(const IntSet& labels) const {
	return data_type.vertex_labeling == Labeling::none ? IntSet{0} : labels;
}

IntSet Scheme::unview_vertex_labels(const IntSet& labels) const {
	return data_type.vertex_labeling == Labeling::none ? IntSet{} : labels;
}

IntSet Scheme::view_edge_labels(Part part, const IntSet& labels) const {
	return ports && data_type.labeling(part) == Labeling::none ? IntSet{0} : labels;
}

IntSet Scheme::unview_edge_labels(Part part, const IntSet& labels) const {
	return ports && data_type.labeling(part) == Labeling::none ? IntSet{} : labels;
}

} // namespace itgm::compression

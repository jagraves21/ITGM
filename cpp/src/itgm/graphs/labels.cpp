#include "itgm/graphs/labels.hpp"

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm {

const char* part_name(Part part) {
	switch (part) {
	case Part::vertex:
		return "vertex";
	case Part::undirected:
		return "undirected";
	case Part::directed:
		return "directed";
	}
	return "?";
}

Alphabets::Alphabets(int vertex, int undirected, int directed)
    : sizes_{vertex, undirected, directed} {
	for (Part p : parts) {
		if (size(p) < 0) {
			throw GraphError(std::string("alphabet size ") + part_name(p) +
			                 " must be an int >= 0, got " + std::to_string(size(p)));
		}
	}
}

Alphabets Alphabets::extend(Part part, int k) const {
	if (k < 0) {
		throw GraphError("cannot extend an alphabet by " + std::to_string(k) +
		                 " labels");
	}
	Alphabets out = *this;
	out.sizes_[static_cast<int>(part)] += k;
	return out;
}

std::string Alphabets::repr() const {
	return "Alphabets(vertex=" + std::to_string(vertex()) +
	       ", undirected=" + std::to_string(undirected()) +
	       ", directed=" + std::to_string(directed()) + ")";
}

LabelMap::LabelMap(std::vector<std::string> names) : names_(std::move(names)) {
	for (std::size_t i = 0; i < names_.size(); ++i) {
		if (!index_.emplace(names_[i], static_cast<int>(i)).second) {
			throw GraphError("duplicate label name " + detail::py_repr(names_[i]));
		}
	}
}

const std::string& LabelMap::name(int label) const {
	if (label < 0) {
		throw GraphError("label must be an int >= 0, got " + std::to_string(label));
	}
	if (static_cast<std::size_t>(label) >= names_.size()) {
		throw GraphError("label " + std::to_string(label) + " is not in this map");
	}
	return names_[static_cast<std::size_t>(label)];
}

int LabelMap::index(const std::string& name) const {
	auto it = index_.find(name);
	if (it == index_.end()) {
		throw GraphError("no label named " + detail::py_repr(name));
	}
	return it->second;
}

LabelMap LabelMap::extend(const std::vector<std::string>& names) const {
	std::vector<std::string> all = names_;
	all.insert(all.end(), names.begin(), names.end());
	return LabelMap(std::move(all));
}

LabelMaps::LabelMaps(std::optional<LabelMap> vertex, std::optional<LabelMap> undirected,
                     std::optional<LabelMap> directed)
    : maps_{std::move(vertex), std::move(undirected), std::move(directed)} {}

const LabelMap* LabelMaps::get(Part part) const {
	const auto& m = maps_[static_cast<int>(part)];
	return m ? &*m : nullptr;
}

void LabelMaps::set(Part part, std::optional<LabelMap> map) {
	maps_[static_cast<int>(part)] = std::move(map);
}

bool LabelMaps::any() const {
	for (const auto& m : maps_) {
		if (m) {
			return true;
		}
	}
	return false;
}

} // namespace itgm

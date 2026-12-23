#include "itgm/compression/names.hpp"

#include <array>
#include <map>
#include <string>
#include <unordered_set>
#include <vector>

namespace itgm::compression {

LabelMaps compressed_label_maps(const Scheme& scheme, const LabelMaps& label_maps) {
	std::array<std::map<int, std::string>, 3> added;
	const auto names_of = [&](Part part) -> std::map<int, std::string>& {
		return added[static_cast<std::size_t>(part)];
	};
	names_of(Part::vertex)[scheme.lam] = "\xCE\x9B";
	if (scheme.ports) {
		const PortLayout& layout = *scheme.ports;
		names_of(Part::vertex)[layout.bridge] = "bridge";
		for (const auto& item : layout.ports) {
			const Part part = item.first;
			const bool directed = part == Part::directed;
			for (int x = 0; x < scheme.pattern.num_vertices(); ++x) {
				names_of(part)[layout.port(part, x)] =
				    (directed ? "tail:" : "port:") + std::to_string(x);
				if (directed) {
					names_of(part)[layout.port(part, x, true)] =
					    "head:" + std::to_string(x);
				}
			}
		}
		for (const auto& [k, at] : layout.pattern_edge_index) {
			names_of(at.first)[at.second] = "edge:" + std::to_string(k);
		}
		if (layout.copies) {
			const auto [part, base] = *layout.copies;
			const LabelMap* names = label_maps.get(Part::vertex);
			for (int i = 0; i < scheme.alphabets.vertex(); ++i) {
				const bool known = names && static_cast<std::size_t>(i) < names->size();
				names_of(part)[base + i] =
				    "label:" + (known ? names->name(i) : std::to_string(i));
			}
		}
	}

	LabelMaps out;
	for (Part part : parts) {
		const LabelMap* old = label_maps.get(part);
		const auto& fresh = names_of(part);
		if (!old && fresh.empty()) {
			continue;
		}
		std::vector<std::string> names;
		std::unordered_set<std::string> taken;
		for (int i = 0; i < scheme.compressed_alphabets.size(part); ++i) {
			std::string name;
			if (const auto it = fresh.find(i); it != fresh.end()) {
				name = it->second;
			} else if (old && static_cast<std::size_t>(i) < old->size()) {
				name = old->name(i);
			} else {
				name = std::to_string(i);
			}
			while (!taken.insert(name).second) {
				name += "'";
			}
			names.push_back(name);
		}
		out.set(part, LabelMap(std::move(names)));
	}
	return out;
}

} // namespace itgm::compression

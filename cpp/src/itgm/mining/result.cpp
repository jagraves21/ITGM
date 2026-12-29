#include "itgm/mining/result.hpp"

#include <algorithm>
#include <iterator>

#include "itgm/errors.hpp"
#include "itgm/mining/saved.hpp"

namespace itgm::mining {

std::vector<int> ExtensionGraph::children(int id) const {
	std::vector<int> out;
	for (auto it = std::lower_bound(links.begin(), links.end(), Link(id, 0));
	     it != links.end() && it->first == id; ++it) {
		out.push_back(it->second);
	}
	return out;
}

std::vector<int> ExtensionGraph::parents(int id) const {
	std::vector<int> out;
	for (const Link& link : links) {
		if (link.second == id) {
			out.push_back(link.first);
		}
	}
	return out;
}

bool MiningResult::exhaustive() const {
	const std::optional<int> width = origin->settings.beam_width;
	if (!complete || !width || sizes.empty()) {
		return complete;
	}
	return std::all_of(sizes.begin(), std::prev(sizes.end()), [&](const SizeCount& x) {
		return x.patterns <= static_cast<std::size_t>(*width);
	});
}

compression::InstanceLists
MiningResult::by_graph(const std::vector<compression::Instance>& instances) const {
	if (!origin) {
		throw MiningError("the result does not come from a search");
	}
	return origin->data->split(instances);
}

} // namespace itgm::mining

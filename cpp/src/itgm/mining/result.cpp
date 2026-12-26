#include "itgm/mining/result.hpp"

#include <algorithm>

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

} // namespace itgm::mining

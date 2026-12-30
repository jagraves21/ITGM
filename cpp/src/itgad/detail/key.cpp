#include "itgad/detail/key.hpp"

#include "itgm/codes/canonical.hpp"

namespace itgad::detail {

Key graph_key(const itgm::Graph& g) {
	const itgm::Graph c = itgm::codes::canonical_graph(g);
	Key out{c.vertex_labels(), {}};
	for (const itgm::Edge& e : c.edges()) {
		out.second.emplace_back(e.is_directed(), e.minus(), e.plus(), e.labels());
	}
	return out;
}

} // namespace itgad::detail

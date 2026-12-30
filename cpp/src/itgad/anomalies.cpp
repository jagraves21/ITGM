#include "itgad/anomalies.hpp"

#include <algorithm>
#include <map>
#include <tuple>
#include <utility>

#include "itgad/change_code.hpp"

namespace itgad {

const char* Anomaly::kind() const {
	const auto gone =
	    std::count_if(changes.begin(), changes.end(), [](const Change& c) {
		    return c.kind == ChangeKind::missing_vertex ||
			       c.kind == ChangeKind::missing_edge;
	    });
	if (gone == 0) {
		return "changed";
	}
	return static_cast<std::size_t>(gone) == changes.size() ? "missing" : "mixed";
}

Findings find_anomalies(const itgm::Graph& data, const itgm::Graph& norm,
                        const Options& options) {
	options.costs.check();
	NearMatches near =
	    near_matches(data, norm, options.max_changes, options.overlap, options.limit);
	const itgm::GraphType& type = data.minimal_type();
	const ChangeCode code(norm, type, data.alphabets());
	std::vector<std::size_t> frequencies(near.matches.size());
	for (const NearMatch& m : near.matches) {
		++frequencies[static_cast<std::size_t>(m.group)];
	}
	std::map<std::vector<Change>, std::pair<double, double>> known;
	Findings out{near.num_instances, near.num_covered, {}};
	out.anomalies.reserve(near.matches.size());
	for (NearMatch& m : near.matches) {
		Anomaly a;
		a.changes = changes_of(data, norm, type, m.vertices, m.edges);
		const auto [at, added] = known.try_emplace(a.changes);
		if (added) {
			at->second = {options.costs.of(a.changes),
			              options.theoretical
			                  ? code.theoretical_length(a.changes)
			                  : static_cast<double>(code.length(a.changes))};
		}
		std::tie(a.cost, a.bits) = at->second;
		a.vertices = std::move(m.vertices);
		a.edges = std::move(m.edges);
		a.frequency = frequencies[static_cast<std::size_t>(m.group)];
		a.score = static_cast<double>(a.frequency) *
		          (options.score == Score::cost ? a.cost : a.bits);
		out.anomalies.push_back(std::move(a));
	}
	// The near matches come sorted by vertices and edges, which settles ties.
	std::stable_sort(out.anomalies.begin(), out.anomalies.end(),
	                 [](const Anomaly& a, const Anomaly& b) {
		                 return std::make_pair(a.score, a.changes.size()) <
						        std::make_pair(b.score, b.changes.size());
	                 });
	return out;
}

} // namespace itgad

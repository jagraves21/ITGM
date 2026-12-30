#include "itgad/anomalies.hpp"

#include <algorithm>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <tuple>
#include <utility>

#include "itgm/compression/collection.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/mining/joined.hpp"

#include "itgad/change_code.hpp"
#include "itgad/extra.hpp"
#include "itgad/extra_code.hpp"

namespace itgad {

namespace {

void sort_by_score(std::vector<Anomaly>& all) {
	// They come sorted by vertices and edges, which settles ties.
	std::stable_sort(all.begin(), all.end(), [](const Anomaly& a, const Anomaly& b) {
		return std::make_pair(a.score, a.changes.size()) <
		       std::make_pair(b.score, b.changes.size());
	});
}

// The near matches of the kinds asked for, with their scores.
std::vector<Anomaly> scored(const itgm::Graph& data, const itgm::Graph& norm,
                            std::vector<NearMatch> matches, const Options& options) {
	const itgm::GraphType& type = data.minimal_type();
	const ChangeCode code(norm, type, data.alphabets());
	std::vector<std::size_t> frequencies(matches.size());
	for (const NearMatch& m : matches) {
		++frequencies[static_cast<std::size_t>(m.group)];
	}
	std::map<std::vector<Change>, std::pair<double, double>> known;
	std::vector<Anomaly> out;
	for (NearMatch& m : matches) {
		Anomaly a;
		a.changes = changes_of(data, norm, type, m.vertices, m.edges);
		const std::string kind = a.kind();
		if ((kind != "missing" && !options.changed) ||
		    (kind != "changed" && !options.missing)) {
			continue;
		}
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
		out.push_back(std::move(a));
	}
	return out;
}

// The extra edges with their scores.
std::vector<Anomaly> scored(const itgm::Graph& data, const itgm::Graph& norm,
                            std::vector<ExtraEdge> extras, const Options& options) {
	const ExtraCode code(norm, data.minimal_type(), data.alphabets());
	std::vector<Anomaly> out;
	for (ExtraEdge& x : extras) {
		Anomaly a;
		for (int v : data.edges()[static_cast<std::size_t>(x.extra)].all_vertices()) {
			if (std::find(x.vertices.begin(), x.vertices.end(), v) ==
			    x.vertices.end()) {
				a.changes.push_back({ChangeKind::extra_vertex, v});
			}
		}
		a.changes.push_back({ChangeKind::extra_edge, x.extra});
		const Attachment how = attachment_of(data, x.vertices, x.extra);
		a.cost = options.costs.of(a.changes);
		a.bits = options.theoretical ? code.theoretical_length(how)
		                             : static_cast<double>(code.length(how));
		a.vertices = std::move(x.vertices);
		a.edges = std::move(x.edges);
		a.extra_edge = x.extra;
		a.frequency = x.frequency;
		const auto frequency = static_cast<double>(x.frequency);
		a.share = frequency / static_cast<double>(extras.size());
		a.score = options.score == Score::cost
		              ? a.share * (a.cost / static_cast<double>(a.changes.size()))
		              : frequency * a.bits;
		out.push_back(std::move(a));
	}
	return out;
}

std::size_t graph_of(const itgm::mining::Joined& joined, int vertex) {
	const auto& starts = joined.vertex_starts();
	const auto next = std::upper_bound(starts.begin(), starts.end(), vertex);
	return static_cast<std::size_t>(next - starts.begin()) - 1;
}

// Gives an anomaly in the joined graph the numbers of the graph that it is in.
void to_its_graph(Anomaly& a, const itgm::mining::Joined& joined) {
	const int first = *std::find_if(a.vertices.begin(), a.vertices.end(),
	                                [](int v) { return v >= 0; });
	a.graph = graph_of(joined, first);
	const int v = joined.vertex_starts()[a.graph];
	const int e = joined.edge_starts()[a.graph];
	for (int& x : a.vertices) {
		x = x < 0 ? x : x - v;
	}
	for (int& x : a.edges) {
		x = x < 0 ? x : x - e;
	}
	for (Change& c : a.changes) {
		if (c.kind == ChangeKind::extra_vertex) {
			c.where -= v;
		} else if (c.kind == ChangeKind::extra_edge) {
			c.where -= e;
		}
	}
	if (a.extra_edge) {
		*a.extra_edge -= e;
	}
}

} // namespace

const char* Anomaly::kind() const {
	if (extra_edge) {
		return "extra";
	}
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

std::vector<Anomaly> Findings::by_bits() const {
	std::vector<Anomaly> out = anomalies;
	out.insert(out.end(), extras.begin(), extras.end());
	const auto key = [](const Anomaly& a) {
		return std::make_pair(static_cast<double>(a.frequency) * a.bits,
		                      a.changes.size());
	};
	std::stable_sort(out.begin(), out.end(), [&](const Anomaly& a, const Anomaly& b) {
		return key(a) < key(b);
	});
	return out;
}

Findings find_anomalies(const itgm::Dataset& collection, const itgm::Graph& norm,
                        const Options& options) {
	options.costs.check();
	itgm::compression::check_labels(collection);
	const itgm::mining::Joined joined(std::make_shared<itgm::Dataset>(collection));
	const itgm::Graph& data = *joined.graph();
	check_norm(data, norm, options.max_changes);
	const auto instances = itgm::compression::find_instances(data, norm, options.limit);
	const Coverage coverage = coverage_of(instances);
	Findings out;
	out.num_instances = coverage.places;
	out.num_covered = coverage.vertices.size();
	std::set<std::size_t> graphs;
	for (int v : coverage.vertices) {
		graphs.insert(graph_of(joined, v));
	}
	out.num_graphs = graphs.size();
	if (options.changed || options.missing) {
		out.anomalies = scored(data, norm,
		                       near_matches(data, norm, instances, options.max_changes,
		                                    options.overlap, options.limit),
		                       options);
	}
	if (options.extra) {
		out.extras = scored(
		    data, norm, extra_edges(data, norm, instances, options.overlap), options);
	}
	sort_by_score(out.anomalies);
	sort_by_score(out.extras);
	if (joined.size() > 1) {
		for (auto* list : {&out.anomalies, &out.extras}) {
			for (Anomaly& a : *list) {
				to_its_graph(a, joined);
			}
		}
	}
	return out;
}

} // namespace itgad

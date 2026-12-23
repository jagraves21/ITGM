#include "itgm/graphs/graph.hpp"

#include <algorithm>
#include <cstdint>
#include <map>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm {

namespace {

void hash_combine(std::size_t& seed, std::size_t v) {
	seed ^= v + 0x9e3779b97f4a7c15ULL + (seed << 6) + (seed >> 2);
}

void hash_ints(std::size_t& seed, const IntSet& s) {
	hash_combine(seed, s.size());
	for (int x : s) {
		hash_combine(seed, std::hash<int>{}(x));
	}
}

} // namespace

Graph::Graph(int num_vertices, std::vector<Edge> edges,
             std::optional<std::vector<IntSet>> vertex_labels,
             std::optional<Alphabets> alphabets)
    : n_(num_vertices), edges_(std::move(edges)) {
	if (n_ < 1) {
		throw GraphError("a graph needs at least one vertex, got " +
		                 std::to_string(num_vertices));
	}
	const auto n = static_cast<std::size_t>(n_);
	if (!vertex_labels) {
		vertex_labels_.assign(n, IntSet{});
	} else {
		vertex_labels_.reserve(vertex_labels->size());
		for (auto& s : *vertex_labels) {
			vertex_labels_.push_back(make_int_set(std::move(s), "vertex labels"));
		}
		if (vertex_labels_.size() != n) {
			throw GraphError("got labels for " + std::to_string(vertex_labels_.size()) +
			                 " vertices, expected " + std::to_string(n_));
		}
	}
	for (std::size_t i = 0; i < edges_.size(); ++i) {
		const IntSet all = edges_[i].all_vertices();
		if (!all.empty() && all.back() >= n_) {
			auto bad =
			    std::find_if(all.begin(), all.end(), [&](int v) { return v >= n_; });
			throw GraphError("edge " + std::to_string(i) + " uses vertex " +
			                 std::to_string(*bad) + ", but n = " + std::to_string(n_));
		}
	}

	for (std::size_t i = 0; i < edges_.size(); ++i) {
		(edges_[i].is_directed() ? directed_ : undirected_)
		    .push_back(static_cast<int>(i));
		total_plus_ += edges_[i].plus().size();
		total_minus_ += edges_[i].minus().size();
	}

	std::array<int, 3> used{};
	for (Part part : parts) {
		std::vector<std::size_t> sizes;
		int top = 0;
		for (const auto& s : label_sets(part)) {
			sizes.push_back(s.size());
			if (!s.empty()) {
				top = std::max(top, s.back() + 1);
			}
		}
		try {
			labeling_of_sizes(sizes);
		} catch (const GraphError&) {
			throw GraphError(std::string(part_name(part)) +
			                 " labels: some elements are labeled and others are not");
		}
		used[static_cast<int>(part)] = top;
		std::map<std::uint64_t, std::uint64_t> counts;
		for (std::size_t size : sizes) {
			++counts[size];
		}
		label_sizes_[static_cast<std::size_t>(part)].assign(counts.begin(),
		                                                    counts.end());
	}
	if (!alphabets) {
		alphabets_ = Alphabets(used[0], used[1], used[2]);
	} else {
		for (Part part : parts) {
			const int u = used[static_cast<int>(part)];
			if (u > alphabets->size(part)) {
				throw GraphError(std::string(part_name(part)) + " label " +
				                 std::to_string(u - 1) +
				                 " is outside the alphabet of size " +
				                 std::to_string(alphabets->size(part)));
			}
		}
		alphabets_ = *alphabets;
	}

	incidence_.assign(n, {});
	for (std::size_t i = 0; i < edges_.size(); ++i) {
		for (int v : edges_[i].all_vertices()) {
			incidence_[static_cast<std::size_t>(v)].push_back(static_cast<int>(i));
		}
	}

	edge_multiset_ = edges_;
	std::sort(edge_multiset_.begin(), edge_multiset_.end());

	// The minimal type.
	GraphType& t = minimal_type_;
	if (!undirected_.empty() && !directed_.empty()) {
		t.directedness = Directedness::mixed;
	} else if (!directed_.empty()) {
		t.directedness = Directedness::directed;
	}
	for (std::size_t i = 0; i < edge_multiset_.size(); ++i) {
		const Edge& e = edge_multiset_[i];
		t.hyper = t.hyper || e.is_hyper();
		t.loops = t.loops || e.is_loop();
		if (i && same_endpoints(edge_multiset_[i - 1], e)) {
			t.multi = true;
		}
	}
	for (Part part : parts) {
		t.set_labeling(part, labeling(part));
	}

	hash_combine(hash_, n);
	hash_combine(hash_, static_cast<std::size_t>(alphabets_.vertex()));
	hash_combine(hash_, static_cast<std::size_t>(alphabets_.undirected()));
	hash_combine(hash_, static_cast<std::size_t>(alphabets_.directed()));
	for (const auto& s : vertex_labels_) {
		hash_ints(hash_, s);
	}
	for (const auto& e : edge_multiset_) {
		hash_combine(hash_, e.is_directed());
		hash_ints(hash_, e.minus());
		hash_ints(hash_, e.plus());
		hash_ints(hash_, e.labels());
	}
}

const std::vector<int>& Graph::incident_edges(int v) const {
	if (v < 0 || v >= n_) {
		throw GraphError("no vertex " + std::to_string(v) + " in a graph with " +
		                 std::to_string(n_) + " vertices");
	}
	return incidence_[static_cast<std::size_t>(v)];
}

std::vector<IntSet> Graph::label_sets(Part part) const {
	if (part == Part::vertex) {
		return vertex_labels_;
	}
	std::vector<IntSet> out;
	for (const auto& e : edges_) {
		if (e.part() == part) {
			out.push_back(e.labels());
		}
	}
	return out;
}

Labeling Graph::labeling(Part part) const {
	std::vector<std::size_t> sizes;
	for (const auto& s : label_sets(part)) {
		sizes.push_back(s.size());
	}
	return labeling_of_sizes(sizes);
}

bool Graph::can_view_as(const GraphType& t) const {
	GraphType m = minimal_type_;
	if (edges_.empty()) {
		m.directedness = t.directedness;
	}
	return m <= t;
}

bool Graph::is_of_type(const GraphType& t) const {
	try {
		validate(t);
	} catch (const GraphTypeError&) {
		return false;
	}
	return true;
}

void Graph::validate(const GraphType& t) const {
	// The minimal type and the counts show that most graphs fit; the rest of the
	// function finds the element to name if one does not.
	if (minimal_type_ <= t && std::all_of(parts.begin(), parts.end(), [&](Part part) {
		    return t.labeling(part) == Labeling::none || label_sizes(part).empty() ||
			       minimal_type_.labeling(part) != Labeling::none;
	    })) {
		return;
	}
	for (std::size_t v = 0; v < vertex_labels_.size(); ++v) {
		if (!labeling_fits(t.vertex_labeling, vertex_labels_[v].size())) {
			throw GraphTypeError("vertex " + std::to_string(v) + " has " +
			                     std::to_string(vertex_labels_[v].size()) +
			                     " labels; vertex labeling is " +
			                     labeling_name(t.vertex_labeling));
		}
	}
	std::map<Edge, std::size_t, bool (*)(const Edge&, const Edge&)> seen(
	    endpoints_less);
	for (std::size_t i = 0; i < edges_.size(); ++i) {
		const Edge& e = edges_[i];
		const std::string at = "edge " + std::to_string(i);
		if (e.is_directed() && t.directedness == Directedness::undirected) {
			throw GraphTypeError(at + " is directed in an undirected type");
		}
		if (!e.is_directed() && t.directedness == Directedness::directed) {
			throw GraphTypeError(at + " is undirected in a directed type");
		}
		if (e.is_hyper() && !t.hyper) {
			throw GraphTypeError(at + " is a hyperedge: " + e.repr());
		}
		if (e.is_loop() && !t.loops) {
			throw GraphTypeError(at + " is a loop: " + e.repr());
		}
		const Labeling l = t.labeling(e.part());
		if (!labeling_fits(l, e.labels().size())) {
			throw GraphTypeError(at + " has " + std::to_string(e.labels().size()) +
			                     " labels; " + part_name(e.part()) +
			                     " edge labeling is " + labeling_name(l));
		}
		if (!t.multi) {
			auto [it, inserted] = seen.emplace(e, i);
			if (!inserted) {
				throw GraphTypeError("edges " + std::to_string(it->second) + " and " +
				                     std::to_string(i) + " are parallel");
			}
		}
	}
}

Graph Graph::as_type(const GraphType& t) const {
	if (!can_view_as(t)) {
		throw GraphTypeError("cannot view a graph of type " + minimal_type_.repr() +
		                     " as " + t.repr());
	}
	std::array<bool, 3> need{};
	bool any = false;
	for (Part p : parts) {
		bool has_elements =
		    p == Part::vertex
		        ? true
		        : (p == Part::undirected ? !undirected_.empty() : !directed_.empty());
		need[static_cast<int>(p)] = labeling(p) == Labeling::none &&
		                            t.labeling(p) != Labeling::none && has_elements;
		any = any || need[static_cast<int>(p)];
	}
	if (!any) {
		return *this;
	}
	std::vector<IntSet> vlabels = vertex_labels_;
	if (need[0]) {
		vlabels.assign(static_cast<std::size_t>(n_), IntSet{0});
	}
	std::vector<Edge> edges;
	edges.reserve(edges_.size());
	for (const auto& e : edges_) {
		edges.push_back(need[static_cast<int>(e.part())] ? e.with_labels({0}) : e);
	}
	std::array<int, 3> sizes{};
	for (Part p : parts) {
		const int s = alphabets_.size(p);
		sizes[static_cast<int>(p)] = need[static_cast<int>(p)] ? std::max(1, s) : s;
	}
	return Graph(n_, std::move(edges), std::move(vlabels),
	             Alphabets(sizes[0], sizes[1], sizes[2]));
}

bool operator==(const Graph& a, const Graph& b) {
	if (&a == &b) {
		return true;
	}
	return a.n_ == b.n_ && a.edges_.size() == b.edges_.size() &&
	       a.alphabets_ == b.alphabets_ && a.vertex_labels_ == b.vertex_labels_ &&
	       a.edge_multiset_ == b.edge_multiset_;
}

std::string Graph::repr() const {
	std::string out = "Graph(num_vertices=" + std::to_string(n_);
	if (!edges_.empty()) {
		std::vector<std::string> items;
		for (const auto& e : edges_) {
			items.push_back(e.repr());
		}
		out += ", edges=[" + detail::join(items, ", ") + "]";
	}
	bool labeled = std::any_of(vertex_labels_.begin(), vertex_labels_.end(),
	                           [](const IntSet& s) { return !s.empty(); });
	if (labeled) {
		std::vector<std::string> items;
		for (const auto& s : vertex_labels_) {
			items.push_back(detail::set_repr(s));
		}
		out += ", vertex_labels=[" + detail::join(items, ", ") + "]";
	}
	return out + ")";
}

} // namespace itgm

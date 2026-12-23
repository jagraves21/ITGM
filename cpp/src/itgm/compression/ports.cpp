#include "itgm/compression/ports.hpp"

#include <algorithm>
#include <string>

#include "itgm/compression/detail/rewrite.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

using itgm::detail::make_set;
using itgm::detail::set_difference;
using itgm::detail::set_union;

PortLayout PortLayout::of(const GraphType& t, const GraphType& content,
                          const Alphabets& a, const Graph& pattern, int lam) {
	PortLayout out;
	out.bridge = lam + 1;
	const int p = pattern.num_vertices();
	const Part host = content.directedness == Directedness::directed ? Part::directed
	                                                                 : Part::undirected;
	int sizes[] = {lam + 2, a.undirected(), a.directed()};
	for (Part part : {Part::undirected, Part::directed}) {
		const bool directed = part == Part::directed;
		if (t.directedness ==
		    (directed ? Directedness::undirected : Directedness::directed)) {
			continue; // the type has no such edges
		}
		int size = std::max(1, a.size(part)); // label 0, if unlabeled or without edges
		out.edge_base[part] = size;
		out.ports[part] = size;
		size += p;
		if (directed) {
			out.head_ports = size;
			size += p;
		}
		if (content.labeling(part) == Labeling::multi) {
			for (int k :
			     directed ? pattern.directed_edges() : pattern.undirected_edges()) {
				out.pattern_edge_index[k] = {part, size++};
			}
		}
		if (content.vertex_labeling == Labeling::multi && part == host) {
			out.copies = {part, size};
			size += a.vertex();
		}
		sizes[static_cast<int>(part)] = size;
	}
	out.alphabets = Alphabets(sizes[0], sizes[1], sizes[2]);
	return out;
}

GraphType PortLayout::compressed_type(GraphType t) {
	if (t.directedness != Directedness::directed) {
		t.undirected_labeling = Labeling::multi;
	}
	if (t.directedness != Directedness::undirected) {
		t.directed_labeling = Labeling::multi;
	}
	return t;
}

namespace detail {

// -- compressing ----------------------------------------------------------------------

namespace {

// One side of an edge: its vertices outside the instances, and the ports of each
// instance on it.
struct Side {
	IntSet outside;
	std::map<int, IntSet> groups;

	// Whether instances on this side have different port sets.
	bool ambiguous() const {
		return std::any_of(groups.begin(), groups.end(), [&](const auto& g) {
			return g.second != groups.begin()->second;
		});
	}
};

} // namespace

void Rewriter::with_ports(Rewrite& out, const Instance* instances,
                          std::size_t count) const {
	const PortLayout& layout = *scheme_.ports;
	const Graph& pattern = scheme_.pattern;
	const int n = data_.num_vertices();
	const int k = static_cast<int>(count);

	auto loop = [&](Part part, int v, IntSet labels) {
		out.edges.push_back(part == Part::directed
		                        ? Edge::directed({v}, {v}, std::move(labels))
								: Edge::undirected({v}, std::move(labels)));
	};
	auto split = [&](const IntSet& vertices) {
		Side side;
		for (int v : vertices) {
			const int i = instance_of(v);
			if (i < 0) {
				side.outside.push_back(v);
			} else {
				side.groups[i].push_back(port_of(v));
			}
		}
		for (auto& item : side.groups) {
			make_set(item.second);
		}
		return side;
	};
	auto add_ports = [&](IntSet& labels, Part part, const IntSet& ports, bool head) {
		for (int x : ports) {
			labels.push_back(layout.port(part, x, head));
		}
	};
	// The side's vertices, with each instance as one vertex.
	auto joined = [&](const Side& side) {
		IntSet vertices = side.outside;
		for (const auto& item : side.groups) {
			vertices.push_back(n + item.first);
		}
		return vertices;
	};
	auto with = [](IntSet vertices, bool add, int v) {
		if (add) {
			vertices.push_back(v);
		}
		return vertices;
	};

	for (int e : out.touched) {
		const Edge& edge = data_.edges()[static_cast<std::size_t>(e)];
		const auto [i, j] = edge_[static_cast<std::size_t>(e)];
		if (i >= 0) {
			IntSet more = set_difference(
			    edge.labels(), pattern.edges()[static_cast<std::size_t>(j)].labels());
			if (!more.empty()) {
				more.push_back(layout.pattern_edge_index.at(j).second);
				loop(edge.part(), n + i, std::move(more));
			}
			continue;
		}
		const Part part = edge.part();
		const bool directed = edge.is_directed();
		const Side tail = split(edge.tail()); // empty for an undirected edge
		const Side head = split(edge.plus()); // or all of an undirected edge
		IntSet labels = scheme_.view_edge_labels(part, edge.labels());
		if (tail.ambiguous() || head.ambiguous()) {
			const int b = n + k + out.bridges++;
			IntSet plus = with(head.outside, !head.groups.empty(), b);
			if (directed) {
				out.edges.push_back(
				    Edge::directed(with(tail.outside, !tail.groups.empty(), b),
					               std::move(plus), std::move(labels)));
			} else {
				out.edges.push_back(
				    Edge::undirected(std::move(plus), std::move(labels)));
			}
			std::map<int, IntSet> connectors;
			for (const auto& [instance, ports] : tail.groups) {
				add_ports(connectors[instance], part, ports, false);
			}
			for (const auto& [instance, ports] : head.groups) {
				add_ports(connectors[instance], part, ports, directed);
			}
			for (auto& [instance, ports] : connectors) {
				out.edges.push_back(
				    directed ? Edge::directed({b}, {n + instance}, std::move(ports))
					         : Edge::undirected({b, n + instance}, std::move(ports)));
			}
			continue;
		}
		if (!tail.groups.empty()) {
			add_ports(labels, part, tail.groups.begin()->second, false);
		}
		if (!head.groups.empty()) {
			add_ports(labels, part, head.groups.begin()->second, directed);
		}
		out.edges.push_back(
		    directed ? Edge::directed(joined(tail), joined(head), std::move(labels))
			         : Edge::undirected(joined(head), std::move(labels)));
	}

	if (!layout.copies) {
		return;
	}
	const auto [host, base] = *layout.copies;
	for (int i = 0; i < k; ++i) {
		const std::vector<int>& vertices = instances[i].vertices;
		for (std::size_t x = 0; x < vertices.size(); ++x) {
			IntSet labels = set_difference(
			    data_.vertex_labels()[static_cast<std::size_t>(vertices[x])],
			    pattern.vertex_labels()[x]);
			if (labels.empty()) {
				continue;
			}
			for (int& label : labels) {
				label += base;
			}
			labels.push_back(layout.port(host, static_cast<int>(x)));
			loop(host, n + i, std::move(labels));
		}
	}
}

// -- decompressing --------------------------------------------------------------------

namespace {

// A label set of one edge part, sorted into the blocks of the layout.
struct Split {
	IntSet own, ports, heads, refs, copies;
};

class PortDecompressor {
public:
	PortDecompressor(const Graph& graph, const Scheme& scheme)
	    : graph_(graph), scheme_(scheme), layout_(*scheme.ports),
	      p_(scheme.pattern.num_vertices()) {
		for (const auto& [k, at] : layout_.pattern_edge_index) {
			refs_[at] = k;
		}
	}

	Graph run();

private:
	enum class Kind { outside, instance, bridge };

	Kind kind(int v) const {
		return kind_[static_cast<std::size_t>(v)];
	}
	Split split(const Edge& e) const;
	void expand(IntSet& out, const IntSet& vertices, const IntSet& ports) const;
	int loop_vertex(const Edge& e) const;
	Edge unbridge(int b, const std::vector<const Edge*>& incident) const;

	const Graph& graph_;
	const Scheme& scheme_;
	const PortLayout& layout_;
	int p_;
	std::map<std::pair<Part, int>, int> refs_; // the pattern edge of a label
	std::vector<Kind> kind_;
	// The new number of an outside vertex, or of an instance's first vertex.
	std::vector<int> start_;
};

Split PortDecompressor::split(const Edge& e) const {
	const Part part = e.part();
	Split out;
	const auto base = layout_.edge_base.find(part);
	const auto port = layout_.ports.find(part);
	const bool has_heads = part == Part::directed && layout_.head_ports;
	const bool has_copies = layout_.copies && layout_.copies->first == part;
	for (int label : e.labels()) {
		if (base != layout_.edge_base.end() && label < base->second) {
			out.own.push_back(label);
		} else if (port != layout_.ports.end() && label < port->second + p_) {
			out.ports.push_back(label - port->second);
		} else if (has_heads && label < *layout_.head_ports + p_) {
			out.heads.push_back(label - *layout_.head_ports);
		} else if (const auto it = refs_.find({part, label}); it != refs_.end()) {
			out.refs.push_back(it->second);
		} else if (has_copies && label >= layout_.copies->second) {
			out.copies.push_back(label - layout_.copies->second);
		} else {
			throw CompressionError("label " + std::to_string(label) +
			                       " has no meaning here");
		}
	}
	return out;
}

// Adds vertices to out, with outside vertices renumbered and Lambda vertices
// replaced by the ports.
void PortDecompressor::expand(IntSet& out, const IntSet& vertices,
                              const IntSet& ports) const {
	if (!ports.empty() && std::none_of(vertices.begin(), vertices.end(), [&](int v) {
		    return kind(v) == Kind::instance;
	    })) {
		throw CompressionError("an edge has ports but no \xCE\x9B vertex for them");
	}
	for (int v : vertices) {
		const int start = start_[static_cast<std::size_t>(v)];
		switch (kind(v)) {
		case Kind::outside:
			out.push_back(start);
			break;
		case Kind::instance:
			if (ports.empty()) {
				throw CompressionError("an edge at \xCE\x9B vertex " +
				                       std::to_string(v) + " has no port");
			}
			for (int x : ports) {
				out.push_back(start + x);
			}
			break;
		case Kind::bridge:
			throw CompressionError("bridge vertex " + std::to_string(v) +
			                       " in an unexpected place");
		}
	}
}

int PortDecompressor::loop_vertex(const Edge& e) const {
	const IntSet& vertices = e.plus();
	if (vertices.size() != 1 || (e.is_directed() && e.tail() != e.head()) ||
	    kind(vertices[0]) != Kind::instance) {
		throw CompressionError(e.repr() + " should be a loop on a \xCE\x9B vertex");
	}
	return vertices[0];
}

// The data edge behind bridge vertex b and the edges at it.
Edge PortDecompressor::unbridge(int b, const std::vector<const Edge*>& incident) const {
	const std::string bridge = "bridge vertex " + std::to_string(b);
	const Edge* main = nullptr;
	int mains = 0;
	for (const Edge* e : incident) {
		const IntSet vertices = e->all_vertices();
		if (std::none_of(vertices.begin(), vertices.end(),
		                 [&](int v) { return kind(v) == Kind::instance; })) {
			main = e;
			++mains;
		}
	}
	if (mains != 1) {
		throw CompressionError(bridge + " needs exactly one main edge");
	}
	const Split s = split(*main);
	if (!s.ports.empty() || !s.heads.empty() || !s.refs.empty() || !s.copies.empty()) {
		throw CompressionError("the main edge at " + bridge + " has ports");
	}
	const IntSet labels = scheme_.unview_edge_labels(main->part(), s.own);
	const bool directed = main->is_directed();
	IntSet tail, head;
	for (const Edge* c : incident) {
		if (c == main) {
			continue;
		}
		if (c->part() != main->part()) {
			throw CompressionError("edges at " + bridge + " mix kinds");
		}
		const auto fail = [&] {
			return CompressionError(c->repr() + " is not a connector of " + bridge);
		};
		IntSet lams = c->all_vertices();
		lams.erase(std::remove(lams.begin(), lams.end(), b), lams.end());
		if (lams.size() != 1 || kind(lams[0]) != Kind::instance ||
		    (directed && (c->tail() != IntSet{b} || c->head() != lams))) {
			throw fail();
		}
		const Split at = split(*c);
		if (!at.own.empty() || !at.refs.empty() || !at.copies.empty() ||
		    (at.ports.empty() && at.heads.empty())) {
			throw fail();
		}
		if (!at.ports.empty()) {
			expand(tail, lams, at.ports);
		}
		if (!at.heads.empty()) {
			expand(head, lams, at.heads);
		}
	}
	const auto without_b = [&](const IntSet& vertices) {
		return set_difference(vertices, {b});
	};
	if (directed) {
		expand(tail, without_b(main->tail()), {});
		expand(head, without_b(main->head()), {});
		return Edge::directed(std::move(tail), std::move(head), labels);
	}
	expand(tail, without_b(main->vertices()), {});
	return Edge::undirected(std::move(tail), labels);
}

Graph PortDecompressor::run() {
	for (Part part : parts) {
		if (graph_.alphabets().size(part) > layout_.alphabets.size(part)) {
			throw CompressionError(std::string("the ") + part_name(part) +
			                       " alphabet of the compressed graph is too large");
		}
	}
	const Graph& pattern = scheme_.pattern;

	// Vertices: outside vertices keep their order, then one block per Lambda vertex.
	std::vector<IntSet> vertex_labels;
	std::vector<int> lams;
	for (int v = 0; v < graph_.num_vertices(); ++v) {
		const IntSet& labels = graph_.vertex_labels()[static_cast<std::size_t>(v)];
		start_.push_back(-1);
		if (labels == IntSet{scheme_.lam}) {
			kind_.push_back(Kind::instance);
			lams.push_back(v);
		} else if (labels == IntSet{layout_.bridge}) {
			kind_.push_back(Kind::bridge);
		} else if (itgm::detail::contains(labels, scheme_.lam) ||
		           itgm::detail::contains(labels, layout_.bridge)) {
			throw CompressionError("vertex " + std::to_string(v) +
			                       " mixes \xCE\x9B or \xCE\xB2 with other labels");
		} else {
			kind_.push_back(Kind::outside);
			start_.back() = static_cast<int>(vertex_labels.size());
			vertex_labels.push_back(scheme_.unview_vertex_labels(labels));
		}
	}
	for (int v : lams) {
		start_[static_cast<std::size_t>(v)] = static_cast<int>(vertex_labels.size());
		vertex_labels.insert(vertex_labels.end(), pattern.vertex_labels().begin(),
		                     pattern.vertex_labels().end());
	}

	// The pattern's edges, once per instance; extra labels are added later.
	std::vector<Edge> edges;
	std::map<std::pair<int, int>, std::size_t> instance_edge;
	const auto shift = [](IntSet vertices, int by) {
		for (int& v : vertices) {
			v += by;
		}
		return vertices;
	};
	for (int v : lams) {
		const int start = start_[static_cast<std::size_t>(v)];
		for (std::size_t k = 0; k < pattern.num_edges(); ++k) {
			const Edge& h = pattern.edges()[k];
			instance_edge[{v, static_cast<int>(k)}] = edges.size();
			edges.push_back(
			    h.is_directed()
			        ? Edge::directed(shift(h.tail(), start), shift(h.head(), start),
					                 h.labels())
					: Edge::undirected(shift(h.vertices(), start), h.labels()));
		}
	}

	std::vector<int> bridge_order;
	std::map<int, std::vector<const Edge*>> at_bridge;
	for (const Edge& e : graph_.edges()) {
		IntSet bridges = e.all_vertices();
		bridges.erase(std::remove_if(bridges.begin(), bridges.end(),
		                             [&](int v) { return kind(v) != Kind::bridge; }),
		              bridges.end());
		if (!bridges.empty()) {
			if (bridges.size() > 1) {
				throw CompressionError(e.repr() + " joins two bridge vertices");
			}
			auto& at = at_bridge[bridges[0]];
			if (at.empty()) {
				bridge_order.push_back(bridges[0]);
			}
			at.push_back(&e);
			continue;
		}
		const Split s = split(e);
		if (!s.refs.empty()) {
			const int v = loop_vertex(e);
			if (s.refs.size() != 1 || !s.ports.empty() || !s.heads.empty() ||
			    !s.copies.empty()) {
				throw CompressionError(e.repr() + " is not an extra-labels loop");
			}
			Edge& at = edges[instance_edge.at({v, s.refs[0]})];
			at = at.with_labels(set_union(at.labels(), s.own));
			continue;
		}
		if (!s.copies.empty()) {
			const int v = loop_vertex(e);
			const IntSet xs = set_union(s.ports, s.heads);
			if (!s.own.empty() || xs.size() != 1) {
				throw CompressionError(e.repr() + " is not a vertex-labels loop");
			}
			IntSet& labels = vertex_labels[static_cast<std::size_t>(
			    start_[static_cast<std::size_t>(v)] + xs[0])];
			labels = set_union(labels, s.copies);
			continue;
		}
		const IntSet labels = scheme_.unview_edge_labels(e.part(), s.own);
		IntSet tail, head;
		if (e.is_directed()) {
			expand(tail, e.tail(), s.ports);
			expand(head, e.head(), s.heads);
			edges.push_back(Edge::directed(std::move(tail), std::move(head), labels));
		} else {
			expand(tail, e.vertices(), s.ports);
			edges.push_back(Edge::undirected(std::move(tail), labels));
		}
	}
	for (int b : bridge_order) {
		edges.push_back(unbridge(b, at_bridge.at(b)));
	}
	const auto n = static_cast<int>(vertex_labels.size());
	return Graph(n, std::move(edges), std::move(vertex_labels), scheme_.alphabets);
}

} // namespace

Graph decompress_ports(const Graph& graph, const Scheme& scheme) {
	return PortDecompressor(graph, scheme).run();
}

} // namespace detail

} // namespace itgm::compression

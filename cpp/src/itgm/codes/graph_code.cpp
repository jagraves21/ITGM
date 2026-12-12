#include "itgm/codes/graph_code.hpp"

#include <algorithm>
#include <cmath>
#include <map>

#include "itgm/codes/subsets.hpp"
#include "itgm/errors.hpp"

namespace itgm::codes {

namespace {

std::pair<bool, bool> parts_present(const GraphType& t) {
	return {t.directedness != Directedness::directed,
	        t.directedness != Directedness::undirected};
}

std::string pname(Part p) {
	return part_name(p);
}

} // namespace

// -- GraphStats -------------------------------------------------------------------

GraphStats GraphStats::of(const Graph& g) {
	GraphStats s;
	std::array<std::map<std::uint64_t, std::uint64_t>, 3> sizes;
	for (const Edge& e : g.edges()) {
		s.ones_plus += e.plus().size();
		s.ones_minus += e.minus().size();
		sizes[static_cast<int>(e.part())][e.labels().size()] += 1;
	}
	for (const auto& labels : g.vertex_labels()) {
		sizes[0][labels.size()] += 1;
	}
	s.num_vertices = static_cast<std::uint64_t>(g.num_vertices());
	s.num_undirected = g.undirected_edges().size();
	s.num_directed = g.directed_edges().size();
	for (int p = 0; p < 3; ++p) {
		s.label_sizes[p].assign(sizes[p].begin(), sizes[p].end());
	}
	return s;
}

std::uint64_t GraphStats::count(Part part) const {
	switch (part) {
	case Part::vertex:
		return num_vertices;
	case Part::undirected:
		return num_undirected;
	case Part::directed:
		return num_directed;
	}
	return 0;
}

bool operator==(const GraphStats& a, const GraphStats& b) {
	return a.num_vertices == b.num_vertices && a.num_undirected == b.num_undirected &&
	       a.num_directed == b.num_directed && a.ones_plus == b.ones_plus &&
	       a.ones_minus == b.ones_minus && a.label_sizes == b.label_sizes;
}

// -- Component --------------------------------------------------------------------

std::string Component::name() const {
	switch (kind) {
	case Kind::vertex_count:
		return "vertex count";
	case Kind::undirected_count:
		return "undirected edge count";
	case Kind::directed_count:
		return "directed edge count";
	case Kind::plus_matrix:
		return "I+";
	case Kind::minus_matrix:
		return "I-";
	case Kind::single_labels:
	case Kind::multi_labels:
		return pname(part) + " labels";
	}
	return "?";
}

// -- GraphCode --------------------------------------------------------------------

GraphCode::GraphCode(GraphType graph_type, Alphabets alphabets, CodeConfig config)
    : type_(graph_type), alphabets_(alphabets), config_(config) {
	using K = Component::Kind;
	const auto [has_u, has_d] = parts_present(type_);
	components_.push_back({K::vertex_count});
	if (has_u) {
		components_.push_back({K::undirected_count});
	}
	if (has_d) {
		components_.push_back({K::directed_count});
	}
	components_.push_back({K::plus_matrix});
	if (has_d) {
		components_.push_back({K::minus_matrix});
	}
	const std::array<bool, 3> present = {true, has_u, has_d};
	for (Part part : itgm::parts) {
		if (!present[static_cast<int>(part)]) {
			continue;
		}
		const Labeling l = type_.labeling(part);
		if (l == Labeling::single) {
			components_.push_back({K::single_labels, part});
		} else if (l == Labeling::multi) {
			components_.push_back({K::multi_labels, part});
		}
	}
}

void GraphCode::check(const Graph& g) const {
	g.validate(type_);
	for (Part part : itgm::parts) {
		if (type_.labeling(part) == Labeling::none) {
			continue;
		}
		const int size = alphabets_.size(part);
		if (g.alphabets().size(part) > size) {
			for (const auto& s : g.label_sets(part)) {
				if (!s.empty() && s.back() >= size) {
					throw CodeError(pname(part) + " label " + std::to_string(s.back()) +
					                " is outside the code's alphabet of size " +
					                std::to_string(size));
				}
			}
		}
	}
}

void GraphCode::encode_component(const Component& c, BitWriter& w,
                                 const Graph& g) const {
	using K = Component::Kind;
	const IntegerCode ic = config_.integer_code;
	const auto n = static_cast<std::uint64_t>(g.num_vertices());
	switch (c.kind) {
	case K::vertex_count:
		integer_encode(ic, w, n);
		return;
	case K::undirected_count:
		integer_encode(ic, w, g.undirected_edges().size() + 1);
		return;
	case K::directed_count:
		integer_encode(ic, w, g.directed_edges().size() + 1);
		return;
	case K::plus_matrix: {
		const std::uint64_t cols = g.edges().size();
		std::vector<std::uint64_t> positions;
		for (std::uint64_t j = 0; j < cols; ++j) {
			for (int v : g.edges()[j].plus()) {
				positions.push_back(static_cast<std::uint64_t>(v) * cols + j);
			}
		}
		matrix_encode(w, std::move(positions), n, cols, config_.count_code, ic);
		return;
	}
	case K::minus_matrix: {
		const auto& directed = g.directed_edges();
		const std::uint64_t cols = directed.size();
		std::vector<std::uint64_t> positions;
		for (std::uint64_t j = 0; j < cols; ++j) {
			for (int v : g.edges()[static_cast<std::size_t>(directed[j])].tail()) {
				positions.push_back(static_cast<std::uint64_t>(v) * cols + j);
			}
		}
		matrix_encode(w, std::move(positions), n, cols, config_.count_code, ic);
		return;
	}
	case K::single_labels: {
		const int size = alphabets_.size(c.part);
		const auto sets = g.label_sets(c.part);
		if (!sets.empty() && size < 1) {
			throw CodeError("the " + pname(c.part) + " alphabet is empty");
		}
		for (const auto& labels : sets) {
			const int label = labels.front();
			if (label >= size) {
				throw CodeError(pname(c.part) + " label " + std::to_string(label) +
				                " is outside the alphabet of size " +
				                std::to_string(size));
			}
			w.write(static_cast<std::uint64_t>(label),
			        size ? ceil_lg(static_cast<std::uint64_t>(size)) : 0);
		}
		return;
	}
	case K::multi_labels: {
		const int size = alphabets_.size(c.part);
		const auto sets = g.label_sets(c.part);
		std::uint64_t largest = 1;
		if (!sets.empty()) {
			largest = 0;
			for (const auto& s : sets) {
				largest = std::max<std::uint64_t>(largest, s.size());
			}
		}
		const std::uint64_t m = largest ? ceil_lg(largest) : 0;
		integer_encode(ic, w, m + 1);
		for (const auto& labels : sets) {
			if (labels.empty()) {
				throw CodeError("a " + pname(c.part) + " label set is empty");
			}
			if (labels.back() >= size) {
				throw CodeError(
				    pname(c.part) + " label " + std::to_string(labels.back()) +
				    " is outside the alphabet of size " + std::to_string(size));
			}
			w.write(labels.size() - 1, m);
			subset_encode(w, std::vector<std::uint64_t>(labels.begin(), labels.end()),
			              static_cast<std::uint64_t>(size));
		}
		return;
	}
	}
}

std::vector<std::pair<std::string, Bits>> GraphCode::parts(const Graph& g) const {
	check(g);
	const Graph c = canonical_graph(g, config_.canonical_form);
	std::vector<std::pair<std::string, Bits>> out;
	for (const Component& comp : components_) {
		BitWriter w;
		encode_component(comp, w, c);
		out.emplace_back(comp.name(), w.bits());
	}
	return out;
}

void GraphCode::encode_to(BitWriter& writer, const Graph& g) const {
	for (const auto& [name, bits] : parts(g)) {
		writer.write_bits(bits);
	}
}

Bits GraphCode::encode(const Graph& g) const {
	BitWriter w;
	encode_to(w, g);
	return w.bits();
}

Graph GraphCode::decode_from(BitReader& reader) const {
	using K = Component::Kind;
	const IntegerCode ic = config_.integer_code;
	std::uint64_t n = 0;
	std::uint64_t nu = 0;
	std::uint64_t nd = 0;
	std::vector<std::uint64_t> plus;
	std::vector<std::uint64_t> minus;
	std::array<std::optional<std::vector<IntSet>>, 3> labels;
	auto count_of = [&](Part p) {
		return p == Part::vertex ? n : (p == Part::undirected ? nu : nd);
	};
	for (const Component& c : components_) {
		switch (c.kind) {
		case K::vertex_count:
			n = integer_decode(ic, reader);
			break;
		case K::undirected_count:
			nu = integer_decode(ic, reader) - 1;
			break;
		case K::directed_count:
			nd = integer_decode(ic, reader) - 1;
			break;
		case K::plus_matrix:
			plus = matrix_decode(reader, n, nu + nd, config_.count_code, ic);
			break;
		case K::minus_matrix:
			minus = matrix_decode(reader, n, nd, config_.count_code, ic);
			break;
		case K::single_labels: {
			const int size = alphabets_.size(c.part);
			const std::uint64_t count = count_of(c.part);
			if (count && size < 1) {
				throw DecodeError("the " + pname(c.part) + " alphabet is empty");
			}
			std::vector<IntSet> sets;
			for (std::uint64_t i = 0; i < count; ++i) {
				const std::uint64_t label =
				    reader.read(ceil_lg(static_cast<std::uint64_t>(size)));
				if (label >= static_cast<std::uint64_t>(size)) {
					throw DecodeError(pname(c.part) + " label " +
					                  std::to_string(label) + " is out of range");
				}
				sets.push_back({static_cast<int>(label)});
			}
			labels[static_cast<int>(c.part)] = std::move(sets);
			break;
		}
		case K::multi_labels: {
			const int size = alphabets_.size(c.part);
			const std::uint64_t m = integer_decode(ic, reader) - 1;
			std::vector<IntSet> sets;
			for (std::uint64_t i = 0, count = count_of(c.part); i < count; ++i) {
				const std::uint64_t k = reader.read(m) + 1;
				if (k > static_cast<std::uint64_t>(size)) {
					throw DecodeError("a set of " + std::to_string(k) + " " +
					                  pname(c.part) +
					                  " labels does not fit an alphabet of size " +
					                  std::to_string(size));
				}
				const auto subset =
				    subset_decode(reader, static_cast<std::uint64_t>(size), k);
				sets.emplace_back(subset.begin(), subset.end());
			}
			labels[static_cast<int>(c.part)] = std::move(sets);
			break;
		}
		}
	}

	const std::uint64_t cols = nu + nd;
	std::vector<std::vector<int>> plus_cols(cols);
	for (std::uint64_t p : plus) {
		plus_cols[p % cols].push_back(static_cast<int>(p / cols));
	}
	std::vector<std::vector<int>> minus_cols(nd);
	for (std::uint64_t p : minus) {
		minus_cols[p % nd].push_back(static_cast<int>(p / nd));
	}
	auto edge_labels = [&](Part p, std::uint64_t j) {
		const auto& sets = labels[static_cast<int>(p)];
		return sets ? (*sets)[j] : IntSet{};
	};
	std::vector<Edge> edges;
	edges.reserve(cols);
	for (std::uint64_t j = 0; j < cols; ++j) {
		if (plus_cols[j].empty()) {
			throw DecodeError("column " + std::to_string(j) + " of I+ is empty");
		}
		if (j < nu) {
			edges.push_back(Edge::undirected(std::move(plus_cols[j]),
			                                 edge_labels(Part::undirected, j)));
		} else {
			auto& tail = minus_cols[j - nu];
			if (tail.empty()) {
				throw DecodeError("column " + std::to_string(j - nu) +
				                  " of I- is empty");
			}
			edges.push_back(Edge::directed(std::move(tail), std::move(plus_cols[j]),
			                               edge_labels(Part::directed, j - nu)));
		}
	}
	try {
		if (n > static_cast<std::uint64_t>(INT32_MAX)) {
			throw GraphError("a graph with " + std::to_string(n) +
			                 " vertices is too large");
		}
		Graph g(static_cast<int>(n), std::move(edges), labels[0], alphabets_);
		g.validate(type_);
		return g;
	} catch (const GraphError& exc) {
		throw DecodeError(std::string("decoded graph is invalid: ") + exc.what());
	}
}

Graph GraphCode::decode(const Bits& bits) const {
	BitReader reader(bits);
	Graph g = decode_from(reader);
	if (!reader.at_end()) {
		throw DecodeError(std::to_string(reader.remaining()) +
		                  " bits left after the codeword");
	}
	return g;
}

Graph GraphCode::decode(const std::string& bits) const {
	return decode(Bits(bits));
}

std::uint64_t GraphCode::component_length(const Component& c,
                                          const GraphStats& s) const {
	using K = Component::Kind;
	const IntegerCode ic = config_.integer_code;
	switch (c.kind) {
	case K::vertex_count:
		return integer_length(ic, s.num_vertices);
	case K::undirected_count:
		return integer_length(ic, s.num_undirected + 1);
	case K::directed_count:
		return integer_length(ic, s.num_directed + 1);
	case K::plus_matrix:
		return matrix_length(s.num_vertices, s.num_undirected + s.num_directed,
		                     s.ones_plus, config_.count_code, ic);
	case K::minus_matrix:
		return matrix_length(s.num_vertices, s.num_directed, s.ones_minus,
		                     config_.count_code, ic);
	case K::single_labels: {
		const std::uint64_t count = s.count(c.part);
		if (!count) {
			return 0;
		}
		const int size = alphabets_.size(c.part);
		if (size < 1) {
			throw CodeError("the " + pname(c.part) + " alphabet is empty");
		}
		return count * ceil_lg(static_cast<std::uint64_t>(size));
	}
	case K::multi_labels:
		break;
	}
	return 0;
}

namespace {

// The checks and the m of a multi-label component.
std::uint64_t
multi_label_bits(const std::vector<std::pair<std::uint64_t, std::uint64_t>>& pairs,
                 int size, Part part) {
	std::uint64_t largest = 1;
	if (!pairs.empty()) {
		largest = pairs.back().first;
		if (pairs.front().first < 1) {
			throw CodeError("a " + pname(part) + " label set is empty");
		}
		if (largest > static_cast<std::uint64_t>(size)) {
			throw CodeError("a set of " + std::to_string(largest) + " " + pname(part) +
			                " labels does not fit an alphabet of size " +
			                std::to_string(size));
		}
	}
	return ceil_lg(largest);
}

} // namespace

std::uint64_t GraphCode::length_of(const GraphStats& stats) const {
	std::uint64_t total = 0;
	for (const Component& c : components_) {
		if (c.kind != Component::Kind::multi_labels) {
			total += component_length(c, stats);
			continue;
		}
		const int size = alphabets_.size(c.part);
		const auto& pairs = stats.label_sizes[static_cast<int>(c.part)];
		const std::uint64_t m = multi_label_bits(pairs, size, c.part);
		total += integer_length(config_.integer_code, m + 1);
		for (auto [k, count] : pairs) {
			total +=
			    count * (m + ceil_lg_binomial(static_cast<std::uint64_t>(size), k));
		}
	}
	return total;
}

double GraphCode::component_theoretical_length(const Component& c,
                                               const GraphStats& s) const {
	using K = Component::Kind;
	const IntegerCode ic = config_.integer_code;
	switch (c.kind) {
	case K::plus_matrix:
		return matrix_theoretical_length(s.num_vertices,
		                                 s.num_undirected + s.num_directed, s.ones_plus,
		                                 config_.count_code, ic);
	case K::minus_matrix:
		return matrix_theoretical_length(s.num_vertices, s.num_directed, s.ones_minus,
		                                 config_.count_code, ic);
	case K::single_labels: {
		const std::uint64_t count = s.count(c.part);
		if (!count) {
			return 0;
		}
		const int size = alphabets_.size(c.part);
		if (size < 1) {
			throw CodeError("the " + pname(c.part) + " alphabet is empty");
		}
		return static_cast<double>(count) * std::log2(static_cast<double>(size));
	}
	case K::multi_labels: {
		const int size = alphabets_.size(c.part);
		const auto& pairs = s.label_sizes[static_cast<int>(c.part)];
		const std::uint64_t m = multi_label_bits(pairs, size, c.part);
		double total = static_cast<double>(integer_length(ic, m + 1));
		for (auto [k, count] : pairs) {
			total += static_cast<double>(count) *
			         (static_cast<double>(m) +
			          lg_binomial(static_cast<std::uint64_t>(size), k));
		}
		return total;
	}
	default:
		return static_cast<double>(component_length(c, s));
	}
}

double GraphCode::theoretical_length_of(const GraphStats& stats) const {
	double total = 0.0;
	for (const Component& c : components_) {
		total += component_theoretical_length(c, stats);
	}
	return total;
}

std::uint64_t GraphCode::length(const Graph& g) const {
	check(g);
	return length_of(GraphStats::of(g));
}

double GraphCode::theoretical_length(const Graph& g) const {
	check(g);
	return theoretical_length_of(GraphStats::of(g));
}

// -- convenience functions --------------------------------------------------------

namespace {

GraphCode code_for(const Graph& g, const std::optional<GraphType>& t,
                   const CodeConfig& config) {
	return GraphCode(t ? *t : g.minimal_type(), g.alphabets(), config);
}

} // namespace

Bits encode(const Graph& g, const std::optional<GraphType>& graph_type,
            const CodeConfig& config) {
	return code_for(g, graph_type, config).encode(g);
}

Graph decode(const Bits& bits, const GraphType& graph_type, const Alphabets& alphabets,
             const CodeConfig& config) {
	return GraphCode(graph_type, alphabets, config).decode(bits);
}

std::uint64_t length(const Graph& g, const std::optional<GraphType>& graph_type,
                     const CodeConfig& config) {
	return code_for(g, graph_type, config).length(g);
}

double theoretical_length(const Graph& g, const std::optional<GraphType>& graph_type,
                          const CodeConfig& config) {
	return code_for(g, graph_type, config).theoretical_length(g);
}

int view_offset(const GraphType& t1, const GraphType& t2) {
	if (!(t1 <= t2)) {
		throw CodeError(t2.repr() + " is not a more general type than " + t1.repr());
	}
	const auto [u1, d1] = parts_present(t1);
	const auto [u2, d2] = parts_present(t2);
	int offset = int(u2 && !u1) + int(d2 && !d1);
	const std::array<std::pair<bool, bool>, 3> present = {
	    std::pair{true, true}, std::pair{u1, u2}, std::pair{d1, d2}};
	for (Part part : itgm::parts) {
		const auto [p1, p2] = present[static_cast<int>(part)];
		const bool multi1 = p1 && t1.labeling(part) == Labeling::multi;
		const bool multi2 = p2 && t2.labeling(part) == Labeling::multi;
		offset += int(multi2) - int(multi1);
	}
	return offset;
}

} // namespace itgm::codes

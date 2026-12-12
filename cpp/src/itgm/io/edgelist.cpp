#include <istream>
#include <ostream>

#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/io/formats.hpp"

namespace itgm::io {

using detail::Location;

Dataset read_edgelist(std::istream& in, const std::string& name, bool directed) {
	detail::Assembler asm_;
	const Part part = directed ? Part::directed : Part::undirected;
	detail::Names vertices;
	std::vector<Edge> edges;
	Location loc(name);
	std::string raw;
	for (int number = 1; detail::read_line(in, raw); ++number) {
		loc.line = number;
		const std::string line(detail::strip(raw));
		if (line.empty() || line[0] == '#' || line[0] == '%') {
			continue;
		}
		const auto tokens = detail::split_ws(detail::replace_all(line, ",", " "));
		if (tokens.size() != 2 && tokens.size() != 3) {
			throw loc.error("expected '<a> <b>' or '<a> <b> <label>'");
		}
		const int a = vertices(tokens[0]);
		const int b = vertices(tokens[1]);
		std::vector<int> labels;
		if (tokens.size() == 3) {
			labels.push_back(asm_.label(part, tokens[2]));
		}
		edges.push_back(directed ? Edge::directed({a}, {b}, labels)
		                         : Edge::undirected({a, b}, labels));
	}
	if (edges.empty()) {
		throw loc.error("the file has no edges", 0);
	}
	const auto n = static_cast<int>(vertices.size());
	asm_.add(n, std::vector<IntSet>(vertices.size()), std::move(edges), name);
	return asm_.build(true);
}

Dataset read_edgelist(const std::string& path, bool directed) {
	auto f = detail::open_in(path);
	return read_edgelist(*f, path, directed);
}

std::string format_edgelist(const Dataset& data) {
	if (data.size() != 1) {
		throw GraphError("an edge list holds one graph, got " +
		                 std::to_string(data.size()));
	}
	const Graph& g = data[0];
	const GraphType& t = g.minimal_type();
	if (t.directedness == Directedness::mixed) {
		throw GraphTypeError("an edge list cannot mix directed and undirected edges");
	}
	if (t.hyper) {
		throw GraphTypeError("an edge list has no hyperedges");
	}
	if (t.vertex_labeling != Labeling::none) {
		throw GraphTypeError("an edge list has no vertex labels");
	}
	const Part part =
	    t.directedness == Directedness::directed ? Part::directed : Part::undirected;
	if (t.labeling(part) == Labeling::multi) {
		throw GraphTypeError("an edge list has at most one label per edge");
	}
	const LabelMap* labels = data.label_maps().get(part);
	std::string out;
	for (const Edge& e : g.edges()) {
		const int a = e.is_directed() ? e.tail().front() : e.vertices().front();
		const int b = e.is_directed() ? e.head().front() : e.vertices().back();
		std::string line = std::to_string(a) + " " + std::to_string(b);
		if (!e.labels().empty()) {
			line += " " + detail::label_text(e.labels().front(), labels);
		}
		out += line + "\n";
	}
	return out;
}

void write_edgelist(const Dataset& data, std::ostream& out) {
	out << format_edgelist(data);
}

void write_edgelist(const Dataset& data, const std::string& path) {
	const std::string text = format_edgelist(data);
	auto f = detail::open_out(path);
	*f << text;
}

} // namespace itgm::io

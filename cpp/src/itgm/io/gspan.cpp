#include <istream>
#include <optional>
#include <ostream>

#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/io/formats.hpp"

namespace itgm::io {

using detail::Location;
using detail::parse_int;
using detail::py_repr;

Dataset read_gspan(std::istream& in, const std::string& name) {
	detail::Assembler asm_;
	Location loc(name);
	struct Current {
		std::vector<IntSet> vlabels;
		std::vector<Edge> edges;
		int line;
	};
	std::optional<Current> current;
	bool done = false;
	auto finish = [&] {
		if (!current) {
			return;
		}
		if (current->vlabels.empty()) {
			throw loc.error("the graph has no vertices", current->line);
		}
		const auto n = static_cast<int>(current->vlabels.size());
		asm_.add(n, current->vlabels, current->edges,
		         name + ", graph starting on line " + std::to_string(current->line));
	};
	std::string raw;
	for (int number = 1; detail::read_line(in, raw); ++number) {
		loc.line = number;
		const auto tokens = detail::split_ws(raw);
		if (tokens.empty()) {
			continue;
		}
		if (done) {
			throw loc.error("text after the final 't # -1'");
		}
		const std::string& key = tokens[0];
		if (key == "t") {
			if (tokens.size() != 3 || tokens[1] != "#") {
				throw loc.error("expected 't # <id>'");
			}
			finish();
			if (tokens[2] == "-1") {
				current.reset();
				done = true;
			} else {
				current = Current{{}, {}, number};
			}
			continue;
		}
		if (!current) {
			throw loc.error(py_repr(key) + " line before the first 't # <id>' line");
		}
		if (key == "v") {
			if (tokens.size() != 3) {
				throw loc.error("expected 'v <id> <label>'");
			}
			const int v = parse_int(tokens[1], loc, "the vertex id");
			if (static_cast<std::size_t>(v) != current->vlabels.size()) {
				throw loc.error("expected vertex id " +
				                std::to_string(current->vlabels.size()) + ", got " +
				                std::to_string(v));
			}
			current->vlabels.push_back({asm_.label(Part::vertex, tokens[2])});
		} else if (key == "e") {
			if (tokens.size() != 4) {
				throw loc.error("expected 'e <id> <id> <label>'");
			}
			const int a = parse_int(tokens[1], loc, "a vertex id");
			const int b = parse_int(tokens[2], loc, "a vertex id");
			for (int v : {a, b}) {
				if (static_cast<std::size_t>(v) >= current->vlabels.size()) {
					throw loc.error("vertex " + std::to_string(v) +
					                " has not been defined");
				}
			}
			const int label = asm_.label(Part::undirected, tokens[3]);
			current->edges.push_back(Edge::undirected({a, b}, {label}));
		} else {
			throw loc.error("unknown line type " + py_repr(key));
		}
	}
	finish();
	return asm_.build(false);
}

Dataset read_gspan(const std::string& path) {
	auto f = detail::open_in(path);
	return read_gspan(*f, path);
}

std::string format_gspan(const Dataset& data, const std::string& unlabeled) {
	const LabelMap* vmap = data.label_maps().get(Part::vertex);
	const LabelMap* umap = data.label_maps().get(Part::undirected);
	std::string out;
	for (std::size_t i = 0; i < data.size(); ++i) {
		const Graph& g = data[i];
		const GraphType& t = g.minimal_type();
		const std::string at = "graph " + std::to_string(i);
		if (t.directedness != Directedness::undirected) {
			throw GraphTypeError(at + ": gSpan graphs are undirected");
		}
		if (t.hyper) {
			throw GraphTypeError(at + ": gSpan has no hyperedges");
		}
		if (t.vertex_labeling == Labeling::multi ||
		    t.undirected_labeling == Labeling::multi) {
			throw GraphTypeError(at + ": gSpan has one label per element");
		}
		out += "t # " + std::to_string(i) + "\n";
		const auto& vl = g.vertex_labels();
		for (std::size_t v = 0; v < vl.size(); ++v) {
			const std::string label =
			    vl[v].empty() ? unlabeled : detail::label_text(vl[v].front(), vmap);
			out += "v " + std::to_string(v) + " " + label + "\n";
		}
		for (const Edge& e : g.edges()) {
			const std::string label =
			    e.labels().empty() ? unlabeled
				                   : detail::label_text(e.labels().front(), umap);
			out += "e " + std::to_string(e.vertices().front()) + " " +
			       std::to_string(e.vertices().back()) + " " + label + "\n";
		}
	}
	return out;
}

namespace {

void check_unlabeled(const std::string& unlabeled) {
	if (unlabeled.empty() || unlabeled.find(' ') != std::string::npos) {
		throw GraphError("unlabeled must be a non-empty string without spaces");
	}
}

} // namespace

void write_gspan(const Dataset& data, std::ostream& out, const std::string& unlabeled) {
	check_unlabeled(unlabeled);
	out << format_gspan(data, unlabeled);
}

void write_gspan(const Dataset& data, const std::string& path,
                 const std::string& unlabeled) {
	check_unlabeled(unlabeled);
	const std::string text = format_gspan(data, unlabeled);
	auto f = detail::open_out(path);
	*f << text;
}

} // namespace itgm::io

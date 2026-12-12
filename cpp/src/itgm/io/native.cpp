#include "itgm/io/native.hpp"

#include <algorithm>
#include <istream>
#include <ostream>

#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/io/label_maps.hpp"

namespace itgm::io {

using detail::Location;
using detail::parse_int;
using detail::py_repr;
using Tokens = std::vector<std::string>;

namespace {

struct Block {
	int n;
	int line;
	std::vector<IntSet> vertex_labels;
	std::vector<Edge> edges;
};

std::vector<int> ints(const Tokens& tokens, std::size_t from, std::size_t to,
                      const Location& loc, const std::string& what) {
	std::vector<int> out;
	for (std::size_t i = from; i < to; ++i) {
		out.push_back(parse_int(tokens[i], loc, what));
	}
	return out;
}

// Splits "<vertices> [: <labels>]"; returns the vertex tokens and the labels.
std::pair<Tokens, std::vector<int>> split_labels(const Tokens& tokens,
                                                 const Location& loc) {
	auto colon = std::find(tokens.begin(), tokens.end(), ":");
	if (colon == tokens.end()) {
		return {tokens, {}};
	}
	const auto i = static_cast<std::size_t>(colon - tokens.begin());
	if (std::find(colon + 1, tokens.end(), ":") != tokens.end()) {
		throw loc.error("more than one ':' on a line");
	}
	if (i + 1 == tokens.size()) {
		throw loc.error("':' must be followed by at least one label");
	}
	return {Tokens(tokens.begin(), colon),
	        ints(tokens, i + 1, tokens.size(), loc, "a label")};
}

std::vector<int> vertices(const Tokens& tokens, std::size_t from, std::size_t to,
                          const Block& block, const Location& loc,
                          const std::string& what) {
	if (from >= to) {
		throw loc.error("the edge " + what + " is empty");
	}
	auto vs = ints(tokens, from, to, loc, "a vertex");
	for (int v : vs) {
		if (v >= block.n) {
			throw loc.error("vertex " + std::to_string(v) +
			                " does not exist; the graph has " +
			                std::to_string(block.n));
		}
	}
	return vs;
}

struct Parsed {
	std::string kind;
	std::optional<Alphabets> alphabets;
	std::vector<Block> blocks;
};

Parsed parse(std::istream& in, Location& loc) {
	Parsed p;
	std::optional<std::string> kind;
	std::string raw;
	for (int number = 1; detail::read_line(in, raw); ++number) {
		loc.line = number;
		const std::string text = raw.substr(0, raw.find('#'));
		const std::string spaced =
		    detail::replace_all(detail::replace_all(text, "->", " -> "), ":", " : ");
		Tokens tokens = detail::split_ws(spaced);
		if (tokens.empty()) {
			continue;
		}
		const std::string key = tokens[0];
		const Tokens args(tokens.begin() + 1, tokens.end());
		if (!kind) {
			if (key != "itgm" || args.size() != 2 ||
			    (args[0] != "graph" && args[0] != "dataset")) {
				throw loc.error(
				    "expected the header 'itgm graph 1' or 'itgm dataset 1', got " +
				    py_repr(detail::strip(text)));
			}
			if (args[1] != "1") {
				throw loc.error("unsupported format version " + py_repr(args[1]));
			}
			kind = args[0];
		} else if (key == "alphabets") {
			if (!p.blocks.empty() || p.alphabets) {
				throw loc.error("'alphabets' must come once, before the first graph");
			}
			if (args.size() != 3) {
				throw loc.error(
				    "'alphabets' takes three sizes: vertex undirected directed");
			}
			auto s = ints(args, 0, 3, loc, "an alphabet size");
			p.alphabets = Alphabets(s[0], s[1], s[2]);
		} else if (key == "graph") {
			if (args.size() != 1) {
				throw loc.error("'graph' takes one number: the number of vertices");
			}
			const int n = parse_int(args[0], loc, "the number of vertices");
			if (n < 1) {
				throw loc.error("a graph needs at least one vertex");
			}
			if (*kind == "graph" && !p.blocks.empty()) {
				throw loc.error("a 'graph' file holds one graph; use 'itgm dataset 1'");
			}
			p.blocks.push_back(Block{n, number, {}, {}});
		} else if (p.blocks.empty()) {
			throw loc.error(py_repr(key) + " line before the first 'graph' line");
		} else if (key == "v") {
			Block& block = p.blocks.back();
			if (args.empty()) {
				throw loc.error("'v' needs a vertex number");
			}
			const int v = parse_int(args[0], loc, "the vertex");
			const auto expected = block.vertex_labels.size();
			if (static_cast<std::size_t>(v) != expected) {
				throw loc.error("expected vertex " + std::to_string(expected) +
				                ", got " + std::to_string(v));
			}
			if (v >= block.n) {
				throw loc.error("vertex " + std::to_string(v) +
				                " does not exist; the graph has " +
				                std::to_string(block.n));
			}
			block.vertex_labels.push_back(make_int_set(
			    ints(args, 1, args.size(), loc, "a label"), "vertex labels"));
		} else if (key == "u") {
			Block& block = p.blocks.back();
			auto [vs, labels] = split_labels(args, loc);
			if (std::find(vs.begin(), vs.end(), "->") != vs.end()) {
				throw loc.error("'->' in an undirected edge; use 'd' for directed");
			}
			block.edges.push_back(Edge::undirected(
			    vertices(vs, 0, vs.size(), block, loc, "vertex set"), labels));
		} else if (key == "d") {
			Block& block = p.blocks.back();
			auto [vs, labels] = split_labels(args, loc);
			if (std::count(vs.begin(), vs.end(), "->") != 1) {
				throw loc.error("a directed edge needs exactly one '->'");
			}
			const auto i = static_cast<std::size_t>(
			    std::find(vs.begin(), vs.end(), "->") - vs.begin());
			auto tail = vertices(vs, 0, i, block, loc, "tail");
			auto head = vertices(vs, i + 1, vs.size(), block, loc, "head");
			block.edges.push_back(Edge::directed(tail, head, labels));
		} else {
			throw loc.error("unknown line type " + py_repr(key));
		}
	}
	if (!kind) {
		throw loc.error("the file is empty; expected the header 'itgm graph 1'", 0);
	}
	if (p.blocks.empty()) {
		throw loc.error("the file has no 'graph' line", 0);
	}
	p.kind = *kind;
	return p;
}

std::vector<Graph> build(const Parsed& p, const Location& loc) {
	for (const Block& b : p.blocks) {
		if (!b.vertex_labels.empty() &&
		    b.vertex_labels.size() != static_cast<std::size_t>(b.n)) {
			throw loc.error("the graph has " + std::to_string(b.n) +
			                    " vertices but only " +
			                    std::to_string(b.vertex_labels.size()) +
			                    " 'v' lines; give every vertex a line or none",
			                b.line);
		}
	}
	std::optional<Alphabets> alphabets = p.alphabets;
	if (!alphabets) {
		std::array<int, 3> sizes{};
		for (const Block& b : p.blocks) {
			for (const auto& s : b.vertex_labels) {
				sizes[0] = std::max(sizes[0], s.empty() ? 0 : s.back() + 1);
			}
			for (const auto& e : b.edges) {
				auto& size = sizes[static_cast<int>(e.part())];
				size = std::max(size, e.labels().empty() ? 0 : e.labels().back() + 1);
			}
		}
		alphabets = Alphabets(sizes[0], sizes[1], sizes[2]);
	}
	std::vector<Graph> graphs;
	for (const Block& b : p.blocks) {
		try {
			std::optional<std::vector<IntSet>> vl;
			if (!b.vertex_labels.empty()) {
				vl = b.vertex_labels;
			}
			graphs.emplace_back(b.n, b.edges, vl, alphabets);
		} catch (const GraphError& exc) {
			throw loc.error(std::string("graph starting here: ") + exc.what(), b.line);
		}
	}
	return graphs;
}

} // namespace

Dataset read_dataset(std::istream& in, const std::string& name,
                     const std::optional<std::string>& labels) {
	Location loc(name);
	Parsed p = parse(in, loc);
	std::vector<Graph> graphs = build(p, loc);
	LabelMaps maps = labels ? read_label_maps(*labels) : LabelMaps();
	if (p.kind == "graph") {
		return Dataset(std::move(graphs.front()), std::move(maps));
	}
	return Dataset(std::move(graphs), std::move(maps));
}

Dataset read_dataset(const std::string& path,
                     const std::optional<std::string>& labels) {
	auto f = detail::open_in(path);
	return read_dataset(*f, path, labels);
}

Graph read_graph(const std::string& path) {
	Dataset data = read_dataset(path);
	if (data.size() != 1) {
		throw GraphError("expected one graph, but the file has " +
		                 std::to_string(data.size()));
	}
	return data[0];
}

namespace {

std::string edge_line(const Edge& e) {
	std::string line = e.is_directed() ? "d " + detail::join_ints(e.tail(), " ") +
	                                         " -> " + detail::join_ints(e.head(), " ")
	                                   : "u " + detail::join_ints(e.vertices(), " ");
	if (!e.labels().empty()) {
		line += " : " + detail::join_ints(e.labels(), " ");
	}
	return line;
}

} // namespace

std::string format_dataset(const Dataset& data) {
	const Alphabets& a = data.alphabets();
	std::string out = std::string("itgm ") + (data.is_single() ? "graph" : "dataset") +
	                  " 1\nalphabets " + std::to_string(a.vertex()) + " " +
	                  std::to_string(a.undirected()) + " " +
	                  std::to_string(a.directed()) + "\n";
	for (const Graph& g : data) {
		out += "graph " + std::to_string(g.num_vertices()) + "\n";
		const auto& vl = g.vertex_labels();
		if (std::any_of(vl.begin(), vl.end(),
		                [](const IntSet& s) { return !s.empty(); })) {
			for (std::size_t v = 0; v < vl.size(); ++v) {
				std::string line = "v " + std::to_string(v);
				if (!vl[v].empty()) {
					line += " " + detail::join_ints(vl[v], " ");
				}
				out += line + "\n";
			}
		}
		for (const Edge& e : g.edges()) {
			out += edge_line(e) + "\n";
		}
	}
	return out;
}

void write_dataset(const Dataset& data, std::ostream& out,
                   const std::optional<std::string>& labels) {
	const std::string text = format_dataset(data);
	if (labels) {
		write_label_maps(data.label_maps(), *labels);
	}
	out << text;
}

void write_dataset(const Dataset& data, const std::string& path,
                   const std::optional<std::string>& labels) {
	const std::string text = format_dataset(data);
	if (labels) {
		write_label_maps(data.label_maps(), *labels);
	}
	auto f = detail::open_out(path);
	*f << text;
}

void write_graph(const Graph& g, const std::string& path) {
	write_dataset(Dataset(g), path);
}

} // namespace itgm::io

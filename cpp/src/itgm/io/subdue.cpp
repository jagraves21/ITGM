#include <istream>
#include <ostream>

#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/io/formats.hpp"

namespace itgm::io {

using detail::Location;
using detail::parse_int;
using detail::py_repr;

namespace {

bool shlex_space(char c) {
	return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

// Python's shlex in POSIX mode, with whitespace_split and % as the comment
// character.
std::vector<std::string> shlex_tokens(const std::string& line, const Location& loc) {
	std::vector<std::string> out;
	std::string token;
	bool quoted = false;
	char state = ' '; // ' ', 'a', a quote, or '\\'
	char escaped_state = 'a';
	std::size_t i = 0;
	auto emit = [&] {
		out.push_back(token);
		token.clear();
		quoted = false;
	};
	while (true) {
		const bool eof = i >= line.size();
		const char c = eof ? '\0' : line[i++];
		if (state == ' ') {
			if (eof) {
				break;
			}
			if (shlex_space(c)) {
				continue;
			}
			if (c == '%') {
				break; // the rest of the line is a comment
			}
			if (c == '\\') {
				escaped_state = 'a';
				state = c;
			} else if (c == '"' || c == '\'') {
				state = c;
			} else {
				token = c;
				state = 'a';
			}
		} else if (state == 'a') {
			if (eof) {
				break;
			}
			if (shlex_space(c)) {
				state = ' ';
				emit();
			} else if (c == '%') {
				state = ' ';
				emit();
				token.clear();
				i = line.size();
			} else if (c == '"' || c == '\'') {
				state = c;
			} else if (c == '\\') {
				escaped_state = 'a';
				state = c;
			} else {
				token += c;
			}
		} else if (state == '"' || state == '\'') {
			quoted = true;
			if (eof) {
				throw loc.error("No closing quotation");
			}
			if (c == state) {
				state = 'a';
			} else if (c == '\\' && state == '"') {
				escaped_state = state;
				state = c;
			} else {
				token += c;
			}
		} else { // escape
			if (eof) {
				throw loc.error("No escaped character");
			}
			if ((escaped_state == '"' || escaped_state == '\'') && c != '\\' &&
			    c != escaped_state) {
				token += '\\';
			}
			token += c;
			state = escaped_state;
		}
	}
	if (state == 'a' && (!token.empty() || quoted)) {
		emit();
	}
	return out;
}

struct Example {
	std::string where;
	std::vector<IntSet> vertex_labels;
	std::vector<Edge> edges;
};

} // namespace

Dataset read_subdue(std::istream& in, const std::string& name, bool e_directed,
                    bool negative) {
	detail::Assembler asm_;
	std::vector<std::pair<bool, Example>> examples;
	bool markers = false;
	Location loc(name);
	Example* current = nullptr;
	std::string raw;
	for (int number = 1; detail::read_line(in, raw); ++number) {
		loc.line = number;
		// Python's lines keep their newline, except a last line without one; it
		// matters after a backslash.
		const auto tokens = shlex_tokens(in.eof() ? raw : raw + "\n", loc);
		if (tokens.empty()) {
			continue;
		}
		const std::string& key = tokens[0];
		if (key == "XP" || key == "XN") {
			if (tokens.size() != 1) {
				throw loc.error(py_repr(key) + " takes no arguments");
			}
			markers = true;
			examples.push_back(
			    {key == "XN",
				 Example{name + ", example starting on line " + std::to_string(number),
				         {},
				         {}}});
			current = &examples.back().second;
			continue;
		}
		if (!current) {
			examples.push_back({false, Example{name, {}, {}}});
			current = &examples.back().second;
		}
		if (key == "v") {
			if (tokens.size() != 3) {
				throw loc.error("expected 'v <id> <label>'");
			}
			const int v = parse_int(tokens[1], loc, "the vertex id");
			const auto expected = current->vertex_labels.size() + 1;
			if (static_cast<std::size_t>(v) != expected) {
				throw loc.error("expected vertex id " + std::to_string(expected) +
				                ", got " + std::to_string(v));
			}
			current->vertex_labels.push_back({asm_.label(Part::vertex, tokens[2])});
		} else if (key == "e" || key == "u" || key == "d") {
			if (tokens.size() != 4) {
				throw loc.error("expected '" + key + " <id> <id> <label>'");
			}
			const auto n = static_cast<int>(current->vertex_labels.size());
			const int a = parse_int(tokens[1], loc, "a vertex id");
			const int b = parse_int(tokens[2], loc, "a vertex id");
			for (int v : {a, b}) {
				if (v < 1 || v > n) {
					throw loc.error("vertex " + std::to_string(v) +
					                " has not been defined");
				}
			}
			const bool directed = key == "d" || (key == "e" && e_directed);
			const int label =
			    asm_.label(directed ? Part::directed : Part::undirected, tokens[3]);
			current->edges.push_back(directed
			                             ? Edge::directed({a - 1}, {b - 1}, {label})
										 : Edge::undirected({a - 1, b - 1}, {label}));
		} else {
			throw loc.error("unknown line type " + py_repr(key));
		}
	}
	if (examples.empty()) {
		throw loc.error("the file has no graphs", 0);
	}
	for (auto& [is_negative, ex] : examples) {
		if (is_negative != negative) {
			continue;
		}
		if (ex.vertex_labels.empty()) {
			throw loc.error(ex.where + ": the graph has no vertices", 0);
		}
		const auto n = static_cast<int>(ex.vertex_labels.size());
		asm_.add(n, ex.vertex_labels, ex.edges, ex.where);
	}
	if (!asm_.size()) {
		throw loc.error(std::string("the file has no ") +
		                    (negative ? "negative" : "positive") + " examples",
		                0);
	}
	return asm_.build(!markers);
}

Dataset read_subdue(const std::string& path, bool e_directed, bool negative) {
	auto f = detail::open_in(path);
	return read_subdue(*f, path, e_directed, negative);
}

namespace {

std::string quote(const std::string& text) {
	bool plain = !text.empty();
	for (char c : text) {
		if (detail::is_space(c) || c == '"' || c == '\'' || c == '%' || c == '\\') {
			plain = false;
		}
	}
	if (plain) {
		return text;
	}
	return "\"" +
	       detail::replace_all(detail::replace_all(text, "\\", "\\\\"), "\"", "\\\"") +
	       "\"";
}

void check(const Graph& g, std::size_t i) {
	const GraphType& t = g.minimal_type();
	if (t.hyper) {
		throw GraphTypeError("graph " + std::to_string(i) +
		                     ": SUBDUE has no hyperedges");
	}
	for (Part part : parts) {
		if (t.labeling(part) == Labeling::multi) {
			throw GraphTypeError("graph " + std::to_string(i) +
			                     ": SUBDUE has one label per element, but " +
			                     part_name(part) + " labels are multi");
		}
	}
}

} // namespace

std::string format_subdue(const Dataset& data, const std::string& unlabeled) {
	const LabelMaps& maps = data.label_maps();
	auto name = [&](Part part, const IntSet& labels) {
		if (labels.empty()) {
			return quote(unlabeled);
		}
		const LabelMap* m = maps.get(part);
		return quote(m ? m->name(labels.front()) : std::to_string(labels.front()));
	};
	std::string out;
	for (std::size_t i = 0; i < data.size(); ++i) {
		const Graph& g = data[i];
		check(g, i);
		if (!data.is_single()) {
			out += "XP\n";
		}
		const auto& vl = g.vertex_labels();
		for (std::size_t v = 0; v < vl.size(); ++v) {
			out +=
			    "v " + std::to_string(v + 1) + " " + name(Part::vertex, vl[v]) + "\n";
		}
		for (const Edge& e : g.edges()) {
			const IntSet& a = e.is_directed() ? e.tail() : e.vertices();
			const IntSet& b = e.is_directed() ? e.head() : e.vertices();
			out += std::string(e.is_directed() ? "d " : "u ") +
			       std::to_string(a.front() + 1) + " " + std::to_string(b.back() + 1) +
			       " " + name(e.part(), e.labels()) + "\n";
		}
	}
	return out.empty() ? "\n" : out;
}

void write_subdue(const Dataset& data, std::ostream& out,
                  const std::string& unlabeled) {
	if (unlabeled.empty()) {
		throw GraphError("unlabeled must be a non-empty string");
	}
	out << format_subdue(data, unlabeled);
}

void write_subdue(const Dataset& data, const std::string& path,
                  const std::string& unlabeled) {
	if (unlabeled.empty()) {
		throw GraphError("unlabeled must be a non-empty string");
	}
	const std::string text = format_subdue(data, unlabeled);
	auto f = detail::open_out(path);
	*f << text;
}

} // namespace itgm::io

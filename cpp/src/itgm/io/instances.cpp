#include "itgm/io/instances.hpp"

#include <algorithm>
#include <istream>
#include <map>
#include <optional>
#include <ostream>
#include <utility>

#include "itgm/compression/detail/matcher.hpp"
#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::io {

using compression::Instance;
using detail::Location;
using detail::py_repr;

namespace {

const std::string header = "itgm instances 1";

std::vector<int> parse_ints(std::vector<std::string>::const_iterator begin,
                            std::vector<std::string>::const_iterator end,
                            const Location& loc, const std::string& what) {
	std::vector<int> out;
	for (; begin != end; ++begin) {
		out.push_back(detail::parse_int(*begin, loc, what));
	}
	return out;
}

using Tokens = std::vector<std::string>;

// The instance on a line, given its tokens, of which the first is i.
Instance parse_instance(const Tokens& tokens, const Location& loc, const Graph& data,
                        const Graph& pattern,
                        const compression::detail::Matcher& matcher) {
	const auto colon = std::find(tokens.begin() + 1, tokens.end(), ":");
	std::vector<int> edges;
	if (colon != tokens.end()) {
		if (colon + 1 == tokens.end()) {
			throw loc.error("':' must be followed by at least one edge");
		}
		edges = parse_ints(colon + 1, tokens.end(), loc, "an edge");
	}
	const std::vector<int> vertices =
	    parse_ints(tokens.begin() + 1, colon, loc, "a vertex");
	for (int v : vertices) {
		if (v >= data.num_vertices()) {
			throw loc.error("vertex " + std::to_string(v) +
			                " does not exist; the data has " +
			                std::to_string(data.num_vertices()));
		}
	}
	try {
		Instance instance = colon == tokens.end() ? matcher.complete(vertices)
		                                          : Instance(vertices, edges);
		compression::check_instances(data, pattern, {instance}, data.minimal_type());
		return instance;
	} catch (const CompressionError& exc) {
		std::string text = exc.what();
		for (const std::string prefix : {"instance 0: ", "instance 0 "}) {
			if (text.compare(0, prefix.size(), prefix) == 0) {
				text.erase(0, prefix.size());
			}
		}
		throw loc.error(text);
	}
}

// The number on a graph line of a collection of count graphs.
std::size_t parse_graph(const Tokens& tokens, const Location& loc, std::size_t count) {
	if (tokens.size() != 2) {
		throw loc.error("expected 'graph' and a graph's number");
	}
	const auto at =
	    static_cast<std::size_t>(detail::parse_int(tokens[1], loc, "a graph"));
	if (at >= count) {
		throw loc.error("graph " + std::to_string(at) +
		                " does not exist; the data has " + std::to_string(count));
	}
	return at;
}

// Reads a file about one graph, or about a collection of them.
std::vector<std::vector<Instance>> read(std::istream& in,
                                        const std::vector<const Graph*>& data,
                                        const Graph& pattern, const std::string& name,
                                        bool collection) {
	std::map<std::size_t, compression::detail::Matcher> matchers;
	std::vector<std::vector<Instance>> out(data.size());
	std::optional<std::size_t> at;
	if (!collection) {
		at = 0;
	}
	Location loc(name);
	bool seen_header = false;
	std::string raw;
	for (int number = 1; detail::read_line(in, raw); ++number) {
		loc.line = number;
		const std::string line = raw.substr(0, raw.find('#'));
		const auto tokens = detail::split_ws(detail::replace_all(line, ":", " : "));
		if (tokens.empty()) {
			continue;
		}
		if (!seen_header) {
			if (tokens != detail::split_ws(header)) {
				throw loc.error("expected the header " + py_repr(header) + ", got " +
				                py_repr(detail::strip(raw)));
			}
			seen_header = true;
			continue;
		}
		if (tokens[0] == "graph") {
			if (!collection) {
				throw loc.error("the instances are in a collection, not one graph");
			}
			at = parse_graph(tokens, loc, data.size());
			continue;
		}
		if (tokens[0] != "i") {
			throw loc.error("unknown line type " + py_repr(tokens[0]));
		}
		if (!at) {
			throw loc.error("a 'graph' line must come before the first instance");
		}
		const Graph& graph = *data[*at];
		const auto matcher = matchers.try_emplace(*at, graph, pattern).first;
		out[*at].push_back(
		    parse_instance(tokens, loc, graph, pattern, matcher->second));
	}
	if (!seen_header) {
		throw loc.error("the file is empty; expected the header " + py_repr(header), 0);
	}
	return out;
}

void add_lines(std::string& out, const std::vector<Instance>& instances) {
	for (const Instance& x : instances) {
		out += "i " + detail::join_ints(x.vertices, " ");
		if (!x.edges.empty()) {
			out += " : " + detail::join_ints(x.edges, " ");
		}
		out += "\n";
	}
}

} // namespace

std::vector<Instance> read_instances(std::istream& in, const Graph& data,
                                     const Graph& pattern, const std::string& name) {
	return std::move(read(in, {&data}, pattern, name, false)[0]);
}

std::vector<Instance> read_instances(const std::string& path, const Graph& data,
                                     const Graph& pattern) {
	auto f = detail::open_in(path);
	return read_instances(*f, data, pattern, path);
}

std::vector<std::vector<Instance>> read_collection_instances(std::istream& in,
                                                             const Dataset& data,
                                                             const Graph& pattern,
                                                             const std::string& name) {
	std::vector<const Graph*> graphs;
	for (const Graph& g : data) {
		graphs.push_back(&g);
	}
	return read(in, graphs, pattern, name, true);
}

std::vector<std::vector<Instance>> read_collection_instances(const std::string& path,
                                                             const Dataset& data,
                                                             const Graph& pattern) {
	auto f = detail::open_in(path);
	return read_collection_instances(*f, data, pattern, path);
}

std::string format_instances(const std::vector<Instance>& instances) {
	std::string out = header + "\n";
	add_lines(out, instances);
	return out;
}

std::string
format_collection_instances(const std::vector<std::vector<Instance>>& instances) {
	std::string out = header + "\n";
	for (std::size_t i = 0; i < instances.size(); ++i) {
		if (!instances[i].empty()) {
			out += "graph " + std::to_string(i) + "\n";
			add_lines(out, instances[i]);
		}
	}
	return out;
}

void write_instances(const std::vector<Instance>& instances, const std::string& path) {
	const std::string text = format_instances(instances);
	auto f = detail::open_out(path);
	*f << text;
}

void write_instances(const std::vector<Instance>& instances, std::ostream& out) {
	out << format_instances(instances);
}

void write_collection_instances(const std::vector<std::vector<Instance>>& instances,
                                const std::string& path) {
	const std::string text = format_collection_instances(instances);
	auto f = detail::open_out(path);
	*f << text;
}

void write_collection_instances(const std::vector<std::vector<Instance>>& instances,
                                std::ostream& out) {
	out << format_collection_instances(instances);
}

} // namespace itgm::io

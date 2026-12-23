#include "itgm/io/instances.hpp"

#include <algorithm>
#include <istream>
#include <ostream>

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

} // namespace

std::vector<Instance> read_instances(std::istream& in, const Graph& data,
                                     const Graph& pattern, const std::string& name) {
	const compression::detail::Matcher matcher(data, pattern);
	std::vector<Instance> instances;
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
		if (tokens[0] != "i") {
			throw loc.error("unknown line type " + py_repr(tokens[0]));
		}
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
			compression::check_instances(data, pattern, {instance},
			                             data.minimal_type());
			instances.push_back(std::move(instance));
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
	if (!seen_header) {
		throw loc.error("the file is empty; expected the header " + py_repr(header), 0);
	}
	return instances;
}

std::vector<Instance> read_instances(const std::string& path, const Graph& data,
                                     const Graph& pattern) {
	auto f = detail::open_in(path);
	return read_instances(*f, data, pattern, path);
}

std::string format_instances(const std::vector<Instance>& instances) {
	std::string out = header + "\n";
	for (const Instance& x : instances) {
		out += "i " + detail::join_ints(x.vertices, " ");
		if (!x.edges.empty()) {
			out += " : " + detail::join_ints(x.edges, " ");
		}
		out += "\n";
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

} // namespace itgm::io

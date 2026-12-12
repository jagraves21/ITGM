#include "itgm/io/label_maps.hpp"

#include <istream>
#include <map>
#include <ostream>

#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"

namespace itgm::io {

using detail::Location;
using detail::py_repr;

namespace {

const std::string header = "itgm labels 1";

Part section(const std::string& line, const Location& loc) {
	if (line.back() != ']') {
		throw loc.error("bad section header " + py_repr(line));
	}
	const std::string name(
	    detail::strip(std::string_view(line).substr(1, line.size() - 2)));
	for (Part p : parts) {
		if (name == part_name(p)) {
			return p;
		}
	}
	throw loc.error("unknown section " + py_repr(line) +
	                "; expected one of [vertex], [undirected], [directed]");
}

} // namespace

LabelMaps read_label_maps(std::istream& in, const std::string& name) {
	Location loc(name);
	std::map<int, std::vector<std::string>> maps;
	std::vector<std::string>* current = nullptr;
	bool seen_header = false;
	std::string raw;
	for (int number = 1; detail::read_line(in, raw); ++number) {
		loc.line = number;
		const std::string line(detail::strip(raw));
		if (line.empty() || line[0] == '#') {
			continue;
		}
		if (!seen_header) {
			if (detail::split_ws(line) != detail::split_ws(header)) {
				throw loc.error("expected the header " + py_repr(header) + ", got " +
				                py_repr(line));
			}
			seen_header = true;
			continue;
		}
		if (line[0] == '[') {
			const Part part = section(line, loc);
			if (maps.count(static_cast<int>(part))) {
				throw loc.error(std::string("section [") + part_name(part) +
				                "] appears twice");
			}
			current = &maps[static_cast<int>(part)];
			continue;
		}
		if (!current) {
			throw loc.error("an entry must follow a section such as [vertex]");
		}
		std::size_t i = 0;
		while (i < line.size() && !detail::is_space(line[i])) {
			++i;
		}
		const int label = detail::parse_int(line.substr(0, i), loc, "the label");
		if (static_cast<std::size_t>(label) != current->size()) {
			throw loc.error("expected label " + std::to_string(current->size()) +
			                ", got " + std::to_string(label));
		}
		const std::string rest(detail::strip(std::string_view(line).substr(i)));
		if (rest.empty()) {
			throw loc.error("label " + std::to_string(label) + " has no name");
		}
		current->push_back(rest);
	}
	if (!seen_header) {
		throw loc.error("the file is empty; expected the header " + py_repr(header), 0);
	}
	try {
		LabelMaps out;
		for (auto& [p, names] : maps) {
			out.set(static_cast<Part>(p), LabelMap(names));
		}
		return out;
	} catch (const GraphError& exc) {
		throw loc.error(exc.what(), 0);
	}
}

LabelMaps read_label_maps(const std::string& path) {
	auto f = detail::open_in(path);
	return read_label_maps(*f, path);
}

namespace {

std::string check_name(const std::string& text, Part part, std::size_t label) {
	const bool bad = text.empty() || std::string(detail::strip(text)) != text ||
	                 text[0] == '#' || text.find('\n') != std::string::npos ||
	                 text.find('\r') != std::string::npos;
	if (bad) {
		throw GraphError(
		    std::string(part_name(part)) + " label " + std::to_string(label) +
		    " has the name " + py_repr(text) +
		    ", which cannot be written: names must be non-empty, on one "
		    "line, not start with '#', and have no surrounding whitespace");
	}
	return text;
}

} // namespace

std::string format_label_maps(const LabelMaps& maps) {
	std::string out = header + "\n";
	for (Part part : parts) {
		const LabelMap* m = maps.get(part);
		if (!m) {
			continue;
		}
		out += std::string("[") + part_name(part) + "]\n";
		std::map<std::string, std::size_t> seen;
		for (std::size_t label = 0; label < m->size(); ++label) {
			const std::string text = check_name(m->names()[label], part, label);
			auto [it, inserted] = seen.emplace(text, label);
			if (!inserted) {
				throw GraphError(std::string(part_name(part)) + " labels " +
				                 std::to_string(it->second) + " and " +
				                 std::to_string(label) + " are both written as " +
				                 py_repr(text));
			}
			out += std::to_string(label) + " " + text + "\n";
		}
	}
	return out;
}

void write_label_maps(const LabelMaps& maps, std::ostream& out) {
	out << format_label_maps(maps);
}

void write_label_maps(const LabelMaps& maps, const std::string& path) {
	const std::string text = format_label_maps(maps);
	auto f = detail::open_out(path);
	*f << text;
}

} // namespace itgm::io

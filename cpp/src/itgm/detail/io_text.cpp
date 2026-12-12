// strerror gives the same messages as Python; MSVC would prefer strerror_s.
#if defined(_MSC_VER) && !defined(_CRT_SECURE_NO_WARNINGS)
#define _CRT_SECURE_NO_WARNINGS
#endif

#include "itgm/detail/io_text.hpp"

#include <cerrno>
#include <cstring>
#include <istream>

#include "itgm/detail/text.hpp"

namespace itgm::detail {

namespace {

std::string reason() {
	const int e = errno;
	if (e == 0) {
		return "cannot open the file";
	}
	return std::strerror(e);
}

} // namespace

std::unique_ptr<std::ifstream> open_in(const std::string& path) {
	errno = 0;
	auto f = std::make_unique<std::ifstream>(path, std::ios::binary);
	if (!*f) {
		throw FileError(path, reason());
	}
	return f;
}

std::unique_ptr<std::ofstream> open_out(const std::string& path) {
	errno = 0;
	auto f = std::make_unique<std::ofstream>(path, std::ios::binary | std::ios::trunc);
	if (!*f) {
		throw FileError(path, reason());
	}
	return f;
}

bool read_line(std::istream& in, std::string& line) {
	if (!std::getline(in, line)) {
		return false;
	}
	if (!line.empty() && line.back() == '\r') {
		line.pop_back();
	}
	return true;
}

FormatError Location::error(const std::string& message, std::optional<int> at) const {
	const int l = at ? *at : line;
	const std::string where = l ? name_ + ", line " + std::to_string(l) : name_;
	return FormatError(where + ": " + message);
}

int parse_int(const std::string& token, const Location& loc, const std::string& what) {
	if (!is_digits(token)) {
		throw loc.error(what + " must be an integer >= 0, got " + py_repr(token));
	}
	std::size_t start = token.find_first_not_of('0');
	const std::string digits = start == std::string::npos ? "0" : token.substr(start);
	if (digits.size() > 9) {
		throw loc.error(what + " " + digits + " is too large");
	}
	return std::stoi(digits);
}

int Names::operator()(const std::string& name) {
	auto it = index_.find(name);
	if (it != index_.end()) {
		return it->second;
	}
	const int i = static_cast<int>(names_.size());
	index_.emplace(name, i);
	names_.push_back(name);
	return i;
}

std::optional<LabelMap> Names::label_map() const {
	if (names_.empty()) {
		return std::nullopt;
	}
	return LabelMap(names_);
}

void Assembler::add(int n, std::vector<IntSet> vertex_labels, std::vector<Edge> edges,
                    std::string where) {
	graphs_.push_back(
	    {n, std::move(vertex_labels), std::move(edges), std::move(where)});
}

Dataset Assembler::build(bool single) const {
	const Alphabets alphabets(static_cast<int>(names_[0].size()),
	                          static_cast<int>(names_[1].size()),
	                          static_cast<int>(names_[2].size()));
	std::vector<Graph> graphs;
	for (const auto& p : graphs_) {
		try {
			graphs.emplace_back(p.n, p.edges, p.vertex_labels, alphabets);
		} catch (const GraphError& exc) {
			throw FormatError(p.where + ": " + exc.what());
		}
	}
	if (graphs.empty()) {
		throw FormatError("no graphs found");
	}
	LabelMaps maps(names_[0].label_map(), names_[1].label_map(), names_[2].label_map());
	if (single) {
		return Dataset(std::move(graphs.front()), std::move(maps));
	}
	return Dataset(std::move(graphs), std::move(maps));
}

std::string label_text(int label, const LabelMap* labels) {
	const std::string text = labels ? labels->name(label) : std::to_string(label);
	bool bad = text.empty();
	for (char c : text) {
		bad = bad || is_space(c);
	}
	if (bad) {
		throw GraphError("label name " + py_repr(text) +
		                 " is empty or contains whitespace; write a dataset without "
		                 "label maps to use the label integers instead");
	}
	return text;
}

} // namespace itgm::detail

// itgm/detail/io_text.hpp -- helpers shared by the readers and writers (not
// public API): opening files, error locations, and label names.
#pragma once

#include <array>
#include <fstream>
#include <iosfwd>
#include <memory>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

#include "itgm/errors.hpp"
#include "itgm/graphs/dataset.hpp"

namespace itgm::detail {

// Opens path for reading or writing; throws FileError(path, reason) on failure.
std::unique_ptr<std::ifstream> open_in(const std::string& path);
std::unique_ptr<std::ofstream> open_out(const std::string& path);

// Reads one line, without its line ending ("\n" or "\r\n"). Returns false at
// the end of the input.
bool read_line(std::istream& in, std::string& line);

// A file name and line number, for error messages.
class Location {
public:
	explicit Location(std::string name) : name_(std::move(name)) {}
	int line = 0;
	const std::string& name() const {
		return name_;
	}
	// "<name>, line <n>: <message>", or "<name>: <message>" for line 0.
	FormatError error(const std::string& message, std::optional<int> at = {}) const;

private:
	std::string name_;
};

// Parses a non-negative decimal integer or throws FormatError.
int parse_int(const std::string& token, const Location& loc, const std::string& what);

// Numbers label names 0, 1, 2, ... in order of first appearance.
class Names {
public:
	int operator()(const std::string& name);
	std::size_t size() const {
		return names_.size();
	}
	std::optional<LabelMap> label_map() const;

private:
	std::vector<std::string> names_;
	std::unordered_map<std::string, int> index_;
};

// Collects graphs read from a foreign format into one Dataset. Label names are
// numbered per part, shared by every graph, and all graphs get the same
// alphabets: one label per name seen.
class Assembler {
public:
	int label(Part part, const std::string& name) {
		return names_[static_cast<int>(part)](name);
	}
	// Adds a graph; where names it in error messages.
	void add(int n, std::vector<IntSet> vertex_labels, std::vector<Edge> edges,
	         std::string where);
	std::size_t size() const {
		return graphs_.size();
	}
	Dataset build(bool single) const;

private:
	struct Pending {
		int n;
		std::vector<IntSet> vertex_labels;
		std::vector<Edge> edges;
		std::string where;
	};
	std::array<Names, 3> names_;
	std::vector<Pending> graphs_;
};

// The name of label as one whitespace-free token.
std::string label_text(int label, const LabelMap* labels);

} // namespace itgm::detail

// The graph formats the tools read and write, chosen by name or file extension.
//
// "-" as a path means standard input or standard output. A .itgm file's label names
// live in a .labels file: the tools read x.labels beside x.itgm when it exists, and
// write one beside the output when the graphs have label names.
#pragma once

#include <optional>
#include <string>
#include <vector>

#include "itgm/graphs/dataset.hpp"

#include "cli/args.hpp"
#include "cli/command.hpp"

namespace itgm::cli {

struct Format {
	std::string name;
	std::vector<std::string> extensions;
	bool writable = true;
	bool folder = false;
	bool networkx = false;
};

std::vector<std::string> format_names(bool writable_only);

// The format named given, or the one path's extension implies.
Format detect(const std::string& path, const std::optional<std::string>& given,
              bool writing = false);

// Throws the error for a GraphML or GML file.
[[noreturn]] void no_networkx();

// Adds the input path, shown as metavar, and the options for reading it. The path can
// be left out if it is optional.
void add_input_options(
    Parser& p, const std::string& metavar = "INPUT",
    const std::string& what = "graph file, TU dataset folder, or - for stdin",
    bool optional = false);
// Adds the options that say how to read files of some formats.
void add_reading_options(Parser& p, const std::string& group);

// Reads the dataset that the input path names, with the input options.
Dataset read_input(const Args& args, Streams& s);
// Reads the dataset at path, with the reading options in args.
Dataset read_file(const std::string& path, const std::optional<std::string>& format,
                  const std::optional<std::string>& labels, const Args& args,
                  Streams& s, bool negative = false);

// Writes data to path. An itgm output also gets a .labels file, at labels or beside
// it, when the dataset has label names. Standard output gets one only if labels is
// given.
void write_output(const Dataset& data, const std::string& path, const Format& fmt,
                  std::optional<std::string> labels, Streams& s);

} // namespace itgm::cli

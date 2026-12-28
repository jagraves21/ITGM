// Shared by the compression commands: the pattern, its instances and the mode.
//
// The pattern is sent with the data's code, so it is read together with the data:
// its labels are matched to the data's (by name where both have names) and it is
// viewed as the data's type.
#pragma once

#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/compression/collection.hpp"
#include "itgm/graphs/dataset.hpp"

#include "cli/args.hpp"
#include "cli/command.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

// -- options ------------------------------------------------------------------------

// Adds the options for reading the pattern file.
void add_pattern_file_options(Parser& p, const std::string& group);
// Adds the data and pattern files and the options for reading them.
void add_data_and_pattern(Parser& p);
// Adds --mode, with more choices than the modes if given.
void add_mode_option(Parser& p, const std::vector<std::string>& more = {});
void add_find_option(Parser& p, const std::string& group);
// Adds the options for finding, reading, choosing and saving instances.
void add_instance_options(Parser& p);

// -- reading ------------------------------------------------------------------------

// The data graphs and the patterns, ready to compress. The data is one graph, or all
// those of a collection. Each pattern has its index in the pattern file.
struct Inputs {
	Dataset data;
	GraphType type;
	LabelMaps label_maps;
	IndexedGraphs patterns;
};

// The patterns in the file at path, with their labels matched to the data's.
IndexedGraphs read_patterns(const std::string& path, const Args& args, Streams& s,
                            const Alphabets& alphabets, const LabelMaps& label_maps);
// Reads the data and the patterns, viewed as the type the options give. There are no
// patterns without a pattern file. Data with several graphs is an error unless --graph
// picks one or the command takes a collection.
Inputs read_data_and_patterns(const Args& args, Streams& s, bool collection = false);
// The data's graph with this index, or its only one. Throws GraphError without an index
// if there are several.
Graph one_graph(const Dataset& data, const std::optional<std::string>& index);
bool has_edges(const Graph& g, Part part);
// The only pattern. Throws GraphError if there are several.
const Graph& one_pattern(const IndexedGraphs& patterns);

// -- instances ----------------------------------------------------------------------

// The instances to compress by, out of how many, and how they were chosen: "best
// set", "greedy", "swaps" or "all".
struct Chosen {
	compression::InstanceLists instances;
	std::vector<int> compressed; // the data graphs that are compressed
	std::size_t total;
	std::string how;

	// How many instances the data is compressed by.
	std::size_t used() const;
};

// The instances in the --instances file, or every one in the data.
compression::InstanceLists candidates(const Args& args, const Inputs& inputs,
                                      const Graph& pattern);
// Chooses disjoint instances among found, and the graphs to compress, as the options
// say.
Chosen choose(const Args& args, const Inputs& inputs, const Graph& pattern,
              const compression::InstanceLists& found, compression::Mode mode,
              const codes::CodeConfig& config, bool theoretical = false);
// How many graphs have an instance.
std::size_t support(const compression::InstanceLists& found);
// Writes an instance file for one graph or a collection.
void write_found(const compression::InstanceLists& found, std::ostream& out);
// Writes the file that --save-instances asks for.
void save_instances(const Args& args, Streams& s,
                    const compression::InstanceLists& instances);

} // namespace itgm::cli

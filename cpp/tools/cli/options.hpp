// Options shared by the commands: the graph type, alphabets and code settings.
#pragma once

#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/config.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/graphs/dataset.hpp"
#include "itgm/graphs/graph_type.hpp"

#include "cli/args.hpp"

namespace itgm::cli {

// (index, graph) pairs.
using IndexedGraphs = std::vector<std::pair<std::size_t, Graph>>;

// Adds the flags that turn on graph type features; base names the type they start
// from, for the help text.
void add_type_options(Parser& p, const std::string& base);
// The smallest type that is at least base and has every feature asked for. Without
// undirected edges in the input, --directed gives a directed type rather than a
// mixed one.
GraphType type_from_args(const Args& args, GraphType base, bool undirected_edges);
// The flags that give t when they start from a simple graph.
std::vector<std::string> type_flags(const GraphType& t);

void add_alphabet_option(Parser& p, bool required);
// Parses a value of --alphabets that the option accepted.
Alphabets parse_alphabets(const std::string& text);
// The input's alphabets, with one label for each part that t labels anew.
Alphabets code_alphabets(const Dataset& data, const GraphType& t);

// Adds --integer-code, --count-code and, if asked, --canonical.
void add_code_options(Parser& p, bool canonical);
codes::CodeConfig config_from_args(const Args& args);

void add_graph_option(Parser& p);
// Every graph, or only graph index; option is the one that gave the index.
IndexedGraphs select_graphs(const Dataset& data,
                            const std::optional<std::string>& index,
                            const std::string& option = "--graph");

// The code that the options select for data, and the graphs to code.
std::pair<codes::GraphCode, IndexedGraphs> input_code(const Args& args,
                                                      const Dataset& data);

// Checks of option values, for Option::check: any integer, and one that is at least
// 0. A count too large for 64 bits becomes the largest one.
std::string check_int(const std::string& text);
std::string check_count(const std::string& text);

void add_precision_option(Parser& p, const std::string& group);

// s with spaces added up to a width.
std::string pad(const std::string& s, std::size_t width);
// s without spaces at its end.
std::string rstrip(std::string s);
// The lines of a table with aligned columns.
std::vector<std::string> table(const std::vector<std::vector<std::string>>& rows);

} // namespace itgm::cli

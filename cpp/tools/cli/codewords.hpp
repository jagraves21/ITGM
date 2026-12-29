// Shared by decode and decompress: the codewords and the graphs they give.
#pragma once

#include <functional>
#include <string>
#include <vector>

#include "itgm/graphs/graph.hpp"

#include "cli/args.hpp"
#include "cli/command.hpp"

namespace itgm::cli {

// Adds the codewords and the options for reading them and saving the graphs.
void add_codeword_options(Parser& p);

// Decodes the codewords that the options name, and saves the graphs that decode finds
// in each.
void decode_all(const Args& args, Streams& s,
                const std::function<std::vector<Graph>(const std::string&)>& decode);

} // namespace itgm::cli

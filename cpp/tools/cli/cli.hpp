// itgm/cli -- the command-line tools: "itgm <command>" and "itgm-<command>".
//
//     convert     converts between graph formats
//     info        prints sizes, alphabets and the minimal type's flags
//     encode      prints each graph's codeword
//     length      prints exact and theoretical codeword lengths
//     decode      decodes codewords back to graphs
//     score       prints the MDL score of a pattern in a data graph
//     compress    prints the codeword of a graph compressed by a pattern
//     decompress  rebuilds graphs from the codewords that compress prints
//     instances   prints every instance of a pattern in a data graph
//     mine        finds the patterns that compress a data graph best
//     results     reads a results folder that mine saved
//
// They follow the Python tools (itgm.cli) option for option and byte for byte,
// except that GraphML and GML, which need networkx, are only in the Python
// tools. Each entry point takes its streams, so the tests run it in-process.
#pragma once

#include <iosfwd>
#include <string>
#include <vector>

namespace itgm::cli {

// The command names, in the order "itgm --help" lists them.
const std::vector<std::string>& command_names();

// Runs "itgm <args>"; returns the exit status (0 success, 1 a bad file, graph or
// codeword, 2 a bad command line).
int main(const std::vector<std::string>& args, std::istream& in, std::ostream& out,
         std::ostream& err);

// Runs "itgm-<name> <args>".
int command_main(const std::string& name, const std::vector<std::string>& args,
                 std::istream& in, std::ostream& out, std::ostream& err);

} // namespace itgm::cli

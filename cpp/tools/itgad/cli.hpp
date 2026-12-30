// itgad/cli -- the command-line tool "itgad", which looks for anomalies.
//
// It follows the Python tool (itgad.cli) option for option and byte for byte, except
// that GraphML and GML are only in the Python tool. It takes its streams, so the tests
// run it in-process.
#pragma once

#include <iosfwd>
#include <string>
#include <vector>

namespace itgad::cli {

// Runs "itgad <args>"; returns the exit status (0 success, 1 a bad file or graph, 2 a
// bad command line).
int main(const std::vector<std::string>& args, std::istream& in, std::ostream& out,
         std::ostream& err);

} // namespace itgad::cli

// What each command of the tools consists of (see cli.hpp).
#pragma once

#include <iosfwd>
#include <string>
#include <vector>

#include "cli/args.hpp"

namespace itgm::cli {

// The path that stands for standard input or standard output.
inline const std::string stdio = "-";

struct Streams {
	std::istream& in;
	std::ostream& out;
	std::ostream& err;
	// The name that warnings and errors start with.
	std::string prog = {};
};

struct Command {
	std::string name;
	std::string description;
	void (*configure)(Parser&);
	int (*run)(const Args&, Streams&);
	// The actions of a command such as "itgm results list FOLDER", in place of
	// configure and run.
	std::vector<Command> actions = {};
};

// Runs a command and returns the exit status. prog is the name in its usage, and shown
// the one that errors in the input are told under.
int execute(const Command& c, const std::string& prog, const std::string& shown,
            const std::vector<std::string>& args, Streams& s);

// Each is defined in the file named after it.
Command convert_command();
Command info_command();
Command encode_command();
Command length_command();
Command decode_command();
Command score_command();
Command compress_command();
Command decompress_command();
Command instances_command();
Command mine_command();
Command results_command();

// An option with these names, or a flag, whose value is stored as dest.
Option opt(std::vector<std::string> names, std::string dest, bool flag = false);

} // namespace itgm::cli

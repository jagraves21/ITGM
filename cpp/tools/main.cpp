// The executables "itgm" and "itgm-<command>". ITGM_COMMAND, when defined, names
// the command of an "itgm-<command>" executable.
#include <iostream>
#include <string>
#include <vector>

#include "cli/cli.hpp"

int main(int argc, char** argv) {
	std::ios::sync_with_stdio(false);
	const std::vector<std::string> args(argv + 1, argv + argc);
#ifdef ITGM_COMMAND
	return itgm::cli::command_main(ITGM_COMMAND, args, std::cin, std::cout, std::cerr);
#else
	return itgm::cli::main(args, std::cin, std::cout, std::cerr);
#endif
}

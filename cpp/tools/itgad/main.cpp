// The executable "itgad".
#include <iostream>
#include <string>
#include <vector>

#include "itgad/cli.hpp"

int main(int argc, char** argv) {
	std::ios::sync_with_stdio(false);
	const std::vector<std::string> args(argv + 1, argv + argc);
	return itgad::cli::main(args, std::cin, std::cout, std::cerr);
}

#include <algorithm>
#include <ostream>

#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_input_options(p);
	add_graph_option(p);
	Option by_part = opt({"--parts"}, "parts", true);
	by_part.help = "print each part of the codeword on its own line, with its name";
	p.add(by_part);
	add_type_options(p, "the input's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, true);
}

int run(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	auto [code, graphs] = input_code(args, data);
	for (std::size_t n = 0; n < graphs.size(); ++n) {
		const auto& [i, g] = graphs[n];
		if (!args.flag("parts")) {
			s.out << code.encode(g).str() << "\n";
			continue;
		}
		if (graphs.size() > 1) {
			s.out << (n ? "\n" : "") << "graph " << i << "\n";
		}
		const auto pieces = code.parts(g);
		std::size_t width = 0;
		for (const auto& [name, bits] : pieces) {
			width = std::max(width, name.size());
		}
		for (const auto& [name, bits] : pieces) {
			s.out << rstrip(pad(name, width) + "  " + bits.str()) << "\n";
		}
	}
	return 0;
}

} // namespace

Command encode_command() {
	return {
	    "encode",
	    "Print the codeword of each graph in a file, one line per graph.\n\n"
	    "The code is the input's minimal type and alphabets, unless the graph type\n"
	    "flags or --alphabets ask for more; all graphs of a file use the same code. "
	    "A\n"
	    "codeword is a string of 0s and 1s. With --parts, each graph's codeword is\n"
	    "printed as its named parts instead, one per line.\n",
	    configure, run};
}

} // namespace itgm::cli

#include "cli/codewords.hpp"
#include "cli/command.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_codeword_options(p);
	add_type_options(p, "a simple graph");
	add_alphabet_option(p, true);
	add_code_options(p, false);
}

int run(const Args& args, Streams& s) {
	const GraphType t = type_from_args(args, GraphType::simple(), false);
	const codes::GraphCode code(t, parse_alphabets(*args.get("alphabets")),
	                            config_from_args(args));
	decode_all(args, s, [&](const std::string& word) {
		return std::vector<Graph>{code.decode(word)};
	});
	return 0;
}

} // namespace

Command decode_command() {
	return {
	    "decode",
	    "Decode codewords back to graphs, and print or save them.\n\n"
	    "Codewords are strings of 0s and 1s; spaces in them are ignored. They come\n"
	    "from the arguments, from --input, or one per line on stdin (blank lines and\n"
	    "lines starting with # are skipped). The receiver must know the code, so the\n"
	    "graph type flags (starting from a simple graph) and --alphabets must match "
	    "the\n"
	    "ones used to encode; itgm info prints them for a graph file. Decoded graphs\n"
	    "are in canonical order and are printed as .itgm, or saved with --output.\n",
	    configure, run};
}

} // namespace itgm::cli

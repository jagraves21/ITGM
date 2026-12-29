#include "cli/command.hpp"
#include "cli/options.hpp"
#include "cli/patterns.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_data_and_pattern(p);
	add_find_option(p, "instances");
	add_type_options(p, "the data's minimal type");
}

int run(const Args& args, Streams& s) {
	const Inputs inputs = read_data_and_patterns(args, s, true);
	const Graph& pattern = one_pattern(inputs.patterns);
	write_found(candidates(args, inputs, pattern), s.out);
	return 0;
}

} // namespace

Command instances_command() {
	return {
	    "instances",
	    "Print every instance of a pattern in a data graph, as an instance file.\n\n"
	    "Each line starting with i lists the data vertices that play the pattern's\n"
	    "vertices, in order, then a colon and the data edges that play its edges.\n"
	    "Vertices and edges are numbered from 0, in file order. Instances may "
	    "overlap;\n"
	    "score and compress choose among them, and read such a file with --instances. "
	    "If the\n"
	    "data has several graphs, a line with graph and its number comes before the "
	    "instances\n"
	    "in each.\n",
	    configure, run};
}

} // namespace itgm::cli

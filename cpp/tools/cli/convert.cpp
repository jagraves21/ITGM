#include "cli/command.hpp"
#include "cli/formats.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_input_options(p);
	p.add(Positional{"output", "OUTPUT", "output file, or - for stdout", false});
	Option to = opt({"--to"}, "to_format");
	to.choices = format_names(true);
	to.help = "output format (default: from the extension; itgm for stdout)";
	to.group = "output";
	p.add(to);
	Option labels = opt({"--out-labels"}, "out_labels");
	labels.metavar = "FILE";
	labels.help = "where an itgm output's label names go (default: the .labels file "
	              "beside it, when there are names)";
	labels.group = "output";
	p.add(labels);
}

int run(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	const std::string output = *args.get("output");
	const Format fmt = detect(output, args.get("to_format"), true);
	write_output(data, output, fmt, args.get("out_labels"), s);
	return 0;
}

} // namespace

Command convert_command() {
	return {
	    "convert",
	    "Convert a graph file to another format.\n\n"
	    "Formats come from the file extensions, or from --from and --to:\n"
	    "itgm (.itgm), subdue (.g), gspan (.gspan), edgelist (.edges, .tsv, .csv),\n"
	    "and tu (a TU Dortmund dataset folder, read only). GraphML (.graphml) and\n"
	    "GML (.gml) need networkx and are only in the Python tools. A .itgm file's\n"
	    "label names are read from and written to the .labels file beside it.\n",
	    configure, run};
}

} // namespace itgm::cli

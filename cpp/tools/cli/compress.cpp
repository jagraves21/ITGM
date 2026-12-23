#include <ostream>

#include "itgm/compression/codeword.hpp"
#include "itgm/compression/names.hpp"
#include "itgm/errors.hpp"

#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/options.hpp"
#include "cli/patterns.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_data_and_pattern(p);
	add_mode_option(p);
	add_instance_options(p);
	Option save = opt({"--save-graph"}, "save_graph");
	save.metavar = "FILE";
	save.help = "write the compressed graph to FILE, in the format its extension names";
	save.group = "output";
	p.add(save);
	add_type_options(p, "the data's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, true);
}

int run(const Args& args, Streams& s) {
	const auto save_graph = args.get("save_graph");
	if (save_graph == stdio || args.get("save_instances") == stdio) {
		throw GraphError("standard output holds the codeword; save to a file");
	}
	std::optional<Format> fmt;
	if (save_graph) {
		fmt = detect(*save_graph, std::nullopt, true);
		if (fmt->networkx) {
			no_networkx();
		}
	}
	const Inputs inputs = read_data_and_patterns(args, s);
	const Graph& pattern = one_pattern(inputs.patterns);
	const codes::CodeConfig config = config_from_args(args);
	compression::CompressOptions options;
	options.mode = compression::mode_from_name(*args.get("mode"));
	options.graph_type = inputs.type;
	options.check = false;
	const auto found = candidates(args, inputs.data, pattern);
	const Chosen chosen = choose(args, inputs, pattern, found, options.mode, config);
	const compression::Compressed c =
	    compress(inputs.data, pattern, chosen.instances, options);
	s.out << encode_compressed(c, config).str() << "\n";
	if (fmt) {
		const LabelMaps maps = compressed_label_maps(c.scheme, inputs.label_maps);
		write_output(Dataset(c.graph, maps), *save_graph, *fmt, std::nullopt, s);
	}
	save_instances(args, s, chosen.instances);
	return 0;
}

} // namespace

Command compress_command() {
	return {
	    "compress",
	    "Print the codeword of a data graph compressed by a pattern's instances.\n\n"
	    "Its length is the L(D|H) that score prints. In the lossless modes decompress\n"
	    "rebuilds the data from it, given the pattern, the data's type flags and\n"
	    "alphabets (itgm info prints them), the mode and the code settings. "
	    "--save-graph\n"
	    "also writes the compressed graph, in which each instance is one vertex "
	    "labeled\n"
	    "\xCE\x9B. The instances are found in the data, or read from a file with "
	    "--instances.\n",
	    configure, run};
}

} // namespace itgm::cli

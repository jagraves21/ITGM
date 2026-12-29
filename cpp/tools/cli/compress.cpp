#include <ostream>

#include "itgm/compression/collection.hpp"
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

// The compressed graph or graphs, with names for the new labels. A graph of a
// collection that is not compressed keeps all its vertices.
Dataset compressed_graphs(const Inputs& inputs, const Graph& pattern,
                          const Chosen& chosen, compression::Mode mode) {
	compression::CompressOptions options;
	options.mode = mode;
	options.graph_type = inputs.type;
	options.check = false;
	std::vector<Graph> graphs;
	std::optional<LabelMaps> maps;
	for (std::size_t i = 0; i < inputs.data.size(); ++i) {
		compression::Compressed c =
		    compress(inputs.data[i], pattern, chosen.instances[i], options);
		LabelMaps own = compressed_label_maps(c.scheme, inputs.label_maps);
		if (maps && *maps != own) {
			throw GraphError("the graphs need different port labels, so they cannot be "
			                 "saved in one file; pick one with --graph");
		}
		maps = std::move(own);
		graphs.push_back(std::move(c.graph));
	}
	return graphs.size() == 1 ? Dataset(graphs.front(), *maps)
	                          : Dataset(std::move(graphs), *maps);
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
	const Inputs inputs = read_data_and_patterns(args, s, true);
	const Graph& pattern = one_pattern(inputs.patterns);
	const codes::CodeConfig config = config_from_args(args);
	compression::LengthOptions options;
	options.mode = compression::mode_from_name(*args.get("mode"));
	options.graph_type = inputs.type;
	options.config = config;
	options.check = false;
	const auto found = candidates(args, inputs, pattern);
	const Chosen chosen = choose(args, inputs, pattern, found, options.mode, config);
	const codes::Bits word = encode_collection(inputs.data, pattern, chosen.instances,
	                                           chosen.compressed, options);
	std::optional<Dataset> graphs;
	if (fmt) {
		graphs = compressed_graphs(inputs, pattern, chosen, options.mode);
	}
	s.out << word.str() << "\n";
	if (fmt) {
		write_output(*graphs, *save_graph, *fmt, std::nullopt, s);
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
	    "--instances. A\n"
	    "data file with several graphs gives one codeword for all of them, in which "
	    "only "
	    "the\n"
	    "graphs that the pattern makes shorter are compressed.\n",
	    configure, run};
}

} // namespace itgm::cli

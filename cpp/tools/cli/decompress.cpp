#include "itgm/compression/collection.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/label_maps.hpp"

#include "cli/codewords.hpp"
#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/options.hpp"
#include "cli/patterns.hpp"

namespace itgm::cli {

using compression::Mode;

namespace {

void configure(Parser& p) {
	add_codeword_options(p);
	Option graphs = opt({"--graphs"}, "graphs");
	graphs.metavar = "N";
	graphs.default_value = "1";
	graphs.help = "how many graphs each codeword holds (default: %(default)s)";
	graphs.group = "input and output";
	graphs.check = check_count;
	p.add(graphs);
	Option pattern = opt({"--pattern"}, "pattern");
	pattern.metavar = "FILE";
	pattern.required = true;
	pattern.help = "the pattern that the data was compressed by";
	pattern.group = "pattern";
	p.add(pattern);
	add_pattern_file_options(p, "pattern");
	add_reading_options(p, "pattern");
	add_mode_option(p);
	add_type_options(p, "a simple graph");
	add_alphabet_option(p, true);
	add_code_options(p, false);
}

int run(const Args& args, Streams& s) {
	const Mode mode = compression::mode_from_name(*args.get("mode"));
	if (!is_lossless(mode)) {
		throw CompressionError(std::string(mode_name(mode)) +
		                       " compression is lossy and cannot be undone");
	}
	const std::string path = *args.get("pattern");
	if (path == stdio && args.list("codewords").empty() &&
	    args.get("input").value_or(stdio) == stdio) {
		throw GraphError("the pattern and the codewords cannot both be standard input");
	}
	const GraphType t = type_from_args(args, GraphType::simple(), false);
	const Alphabets alphabets = parse_alphabets(*args.get("alphabets"));
	const auto labels = args.get("labels");
	const LabelMaps maps = labels ? io::read_label_maps(*labels) : LabelMaps();
	const IndexedGraphs patterns = read_patterns(path, args, s, alphabets, maps);
	Graph pattern = one_pattern(patterns);
	if (!pattern.can_view_as(t)) {
		throw CompressionError(
		    "the pattern does not fit the graph type; give the data's type flags");
	}
	pattern = pattern.as_type(t);
	const codes::CodeConfig config = config_from_args(args);
	const std::uint64_t count = std::stoull(*args.get("graphs"));
	decode_all(args, s, [&](const std::string& word) {
		return decode_collection(codes::Bits(word), count, pattern, t, alphabets,
		                         config, mode);
	});
	return 0;
}

} // namespace

Command decompress_command() {
	return {
	    "decompress",
	    "Rebuild data graphs from the codewords that compress prints.\n\n"
	    "Codewords are read as in decode. The receiver must know the pattern and the\n"
	    "code: --mode, the graph type flags (starting from a simple graph), "
	    "--alphabets\n"
	    "and the code settings must match the ones used to compress. itgm info prints "
	    "the\n"
	    "data's flags and alphabets. Only the lossless modes can be undone. The "
	    "rebuilt\n"
	    "graph is the data with its vertices in another order; it is printed as .itgm, "
	    "or\n"
	    "saved with --output. A compressed collection is one codeword, and --graphs "
	    "says "
	    "how\n"
	    "many graphs it holds.\n",
	    configure, run};
}

} // namespace itgm::cli

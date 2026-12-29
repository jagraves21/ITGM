#include <iterator>
#include <ostream>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

#include "cli/command.hpp"
#include "cli/options.hpp"
#include "cli/patterns.hpp"

namespace itgm::cli {

using compression::Mode;

namespace {

void configure(Parser& p) {
	add_data_and_pattern(p);
	add_mode_option(p, {"all"});
	add_instance_options(p);
	Option theoretical = opt({"--theoretical"}, "theoretical", true);
	theoretical.help = "choose instances by theoretical lengths, and print those";
	theoretical.group = "output";
	p.add(theoretical);
	add_precision_option(p, "output");
	add_type_options(p, "the data's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, false);
}

int run(const Args& args, Streams& s) {
	const Inputs inputs = read_data_and_patterns(args, s, true);
	std::vector<Mode> modes(std::begin(compression::modes),
	                        std::end(compression::modes));
	if (*args.get("mode") != "all") {
		modes = {compression::mode_from_name(*args.get("mode"))};
	}
	if (args.get("save_instances")) {
		one_pattern(inputs.patterns);
		if (modes.size() > 1) {
			throw CompressionError("--save-instances needs one mode, not all");
		}
	}
	if (args.get("instances")) {
		one_pattern(inputs.patterns);
	}
	const bool several = inputs.patterns.size() > 1;
	const bool theoretical = args.flag("theoretical");
	const int precision = theoretical ? std::stoi(*args.get("precision")) : 0;

	compression::LengthOptions options;
	options.graph_type = inputs.type;
	options.config = config_from_args(args);
	options.check = false;
	const std::size_t count = inputs.data.size();
	std::vector<std::string> header = {"instances"};
	if (count > 1) {
		header.insert(header.end(), {"graphs", "compressed"});
	}
	header.insert(header.end(), {"L(H)", "L(D|H)", "total", "L(D)", "ratio"});
	// Each row starts with the pattern and the mode, if they differ between rows.
	std::vector<std::string> names;
	if (several) {
		names.emplace_back("pattern");
	}
	if (modes.size() > 1) {
		names.emplace_back("mode");
	}
	std::vector<std::vector<std::string>> rows;
	Chosen chosen;
	for (const auto& [i, pattern] : inputs.patterns) {
		try {
			const auto found = candidates(args, inputs, pattern);
			for (Mode mode : modes) {
				options.mode = mode;
				chosen = choose(args, inputs, pattern, found, mode, options.config,
				                theoretical);
				const auto measure = theoretical
				                         ? compression::theoretical_collection_score
				                         : compression::collection_score;
				const compression::Score score = measure(
				    inputs.data, pattern, chosen.instances, chosen.compressed, options);
				std::vector<std::string> row;
				if (several) {
					row.push_back(std::to_string(i));
				}
				if (modes.size() > 1) {
					row.emplace_back(mode_name(mode));
				}
				row.push_back(std::to_string(chosen.used()) + " of " +
				              std::to_string(chosen.total));
				if (count > 1) {
					row.push_back(std::to_string(support(found)) + " of " +
					              std::to_string(count));
					row.push_back(std::to_string(chosen.compressed.size()));
				}
				for (double x :
				     {score.pattern, score.data, score.total(), score.uncompressed}) {
					row.push_back(detail::format_fixed(x, precision));
				}
				row.push_back(detail::format_fixed(score.ratio(), 3));
				rows.push_back(std::move(row));
			}
		} catch (const CompressionError& exc) {
			const std::string where =
			    several ? "pattern " + std::to_string(i) + ": " : "";
			throw CompressionError(where + exc.what());
		}
	}
	std::vector<std::vector<std::string>> lines;
	if (rows.size() == 1) {
		rows[0][0] += " (" + chosen.how + ")";
		for (std::size_t c = 0; c < header.size(); ++c) {
			lines.push_back({header[c], rows[0][c]});
		}
	} else {
		names.insert(names.end(), header.begin(), header.end());
		lines = std::move(rows);
		lines.insert(lines.begin(), names);
	}
	for (const std::string& line : table(lines)) {
		s.out << line << "\n";
	}
	save_instances(args, s, chosen.instances);
	return 0;
}

} // namespace

Command score_command() {
	return {
	    "score",
	    "Print the MDL score of a pattern in a data graph: L(H) + L(D|H).\n\n"
	    "L(H) is the pattern's codeword length and L(D|H) that of the data compressed "
	    "by\n"
	    "the pattern's instances; L(D) is the data's own length, and the ratio is the\n"
	    "total over L(D), so a pattern that compresses the data has a ratio below 1. "
	    "The\n"
	    "instances are found in the data, or read from a file with --instances. A "
	    "pattern\n"
	    "file with several graphs gives one row per pattern, and --mode all one row "
	    "per\n"
	    "mode. Lengths are exact, in bits, unless --theoretical is given. The code is\n"
	    "chosen as in encode, from the data. If the data has several graphs, only "
	    "those "
	    "that\n"
	    "the pattern makes shorter are compressed; graphs tells how many have the "
	    "pattern, and\n"
	    "compressed how many are compressed.\n",
	    configure, run};
}

} // namespace itgm::cli

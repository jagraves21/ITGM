#include <ostream>

#include "itgm/detail/text.hpp"

#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_input_options(p);
	add_graph_option(p);
	Option exact = opt({"--exact"}, "exact", true);
	exact.help = "print only the exact length of each graph";
	exact.group = "output";
	p.add(exact);
	Option theoretical = opt({"--theoretical"}, "theoretical", true);
	theoretical.help = "print only the theoretical length of each graph";
	theoretical.group = "output";
	p.add(theoretical);
	p.exclusive("exact", "theoretical");
	add_precision_option(p, "output");
	add_type_options(p, "the input's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, false);
}

int run(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	auto [code, graphs] = input_code(args, data);
	const int precision = std::stoi(*args.get("precision"));
	std::vector<std::vector<std::string>> rows;
	for (const auto& [i, g] : graphs) {
		rows.push_back({std::to_string(i), std::to_string(code.length(g)),
		                detail::format_fixed(code.theoretical_length(g), precision)});
	}
	std::vector<std::string> lines;
	if (args.flag("exact") || args.flag("theoretical")) {
		const std::size_t column = args.flag("exact") ? 1 : 2;
		for (const auto& r : rows) {
			lines.push_back(r[column]);
		}
	} else if (rows.size() == 1) {
		lines = table({{"exact", rows[0][1]}, {"theoretical", rows[0][2]}});
	} else {
		rows.insert(rows.begin(), {"graph", "exact", "theoretical"});
		lines = table(rows);
	}
	for (const auto& l : lines) {
		s.out << l << "\n";
	}
	return 0;
}

} // namespace

Command length_command() {
	return {
	    "length",
	    "Print the exact and theoretical codeword lengths of each graph in a file.\n\n"
	    "Lengths depend only on counts, so they need no canonical form and are fast "
	    "on\n"
	    "large graphs. The exact length is the codeword's number of bits; the\n"
	    "theoretical length replaces each ceil(lg x) of a fixed-length or subset "
	    "code\n"
	    "with lg x. The code is chosen as in encode.\n",
	    configure, run};
}

} // namespace itgm::cli

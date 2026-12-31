#include <algorithm>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <iterator>
#include <limits>
#include <ostream>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"
#include "itgm/mining/miner.hpp"

#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/mining.hpp"
#include "cli/options.hpp"
#include "cli/patterns.hpp"

namespace itgm::cli {

using mining::MinedPattern;
using mining::MiningResult;

namespace {

// -- options ------------------------------------------------------------------------

// The options that can be given with --resume.
const std::vector<std::string> with_resume = {"resume", "max_size", "max_patterns",
                                              "max_disk", "precision"};
// Those that need --output.
const std::vector<std::string> with_output = {"save_instances", "extension_graph",
                                              "combine", "max_disk"};

template <typename T, std::size_t N>
std::vector<std::string> names_of(const T (&values)[N], const char* (*name_of)(T)) {
	std::vector<std::string> out;
	for (T x : values) {
		out.emplace_back(name_of(x));
	}
	return out;
}

void configure(Parser& p) {
	add_input_options(p, "DATA", "data graph file, TU dataset folder, or -", true);
	add_graph_option(p);

	const auto add = [&](const std::string& group, Option o, const std::string& help) {
		o.group = group;
		o.help = help;
		p.add(std::move(o));
	};
	const auto number = [](const std::string& name, const std::string& dest,
	                       const std::string& metavar) {
		Option o = opt({name}, dest);
		o.metavar = metavar;
		o.check = check_count;
		return o;
	};
	const auto choice = [](const std::string& name, const std::string& dest,
	                       std::vector<std::string> choices, const std::string& usual) {
		Option o = opt({name}, dest);
		o.choices = std::move(choices);
		o.default_value = usual;
		return o;
	};

	const std::string search = "search";
	Option top = number("--top", "top", "K");
	top.default_value = "10";
	add(search, top, "how many patterns to report (default: %(default)s)");
	add(search, number("--max-size", "max_size", "N"),
	    "largest pattern: its edges, plus its labels beyond the first on each vertex "
	    "and edge (default: as far as fits)");
	Option least = number("--min-instances", "min_instances", "N");
	least.default_value = "2";
	add(search, least,
	    "disjoint instances that a pattern must have (default: %(default)s)");
	Option graphs = number("--min-graphs", "min_graphs", "N");
	graphs.default_value = "1";
	add(search, graphs,
	    "graphs of a collection that must have an instance of a pattern (default: "
	    "%(default)s)");
	add(search,
	    choice("--search", "search", names_of(mining::searches, mining::search_name),
	           "breadth-first"),
	    "breadth-first grows every pattern, and beam only the best of each size; "
	    "best-first always grows the best pattern found so far, depth-first the best "
	    "of those grown from the last one, and random the first one on a random walk "
	    "to larger and larger patterns (default: %(default)s)");
	add(search, number("--beam-width", "beam_width", "N"),
	    "how many patterns of each size a beam search grows further (default: " +
	        std::to_string(mining::default_beam_width) + ")");
	add(search, number("--max-patterns", "max_patterns", "N"),
	    "how many patterns a best-first, depth-first or random search may find "
	    "(default: " +
	        std::to_string(mining::default_max_patterns) +
	        " without --max-size, else no limit)");
	add(search, number("--draws", "draws", "N"),
	    "how many patterns a random search draws at each step of a walk, to go to the "
	    "best of them; more is less random (default: " +
	        std::to_string(mining::default_draws) + ")");
	add(search, number("--seed", "seed", "N"),
	    "another number gives a random search other walks (default: 0)");
	add(search,
	    choice("--selection", "selection",
	           names_of(mining::selections, mining::selection_name), "two-stage"),
	    "how to choose the instances behind a score; two-stage uses greedy, then auto "
	    "for the best of each size (default: %(default)s)");
	add(search, number("--rescore", "rescore", "N"),
	    "how many patterns of each size two-stage selection scores again with auto, at "
	    "least as many as --top; more is slower (default: " +
	        std::to_string(mining::default_rescore) +
	        ", or twice the beam width if that is more)");
	add(search,
	    choice("--duplicates", "duplicates",
	           names_of(mining::duplicate_checks, mining::duplicates_name), "auto"),
	    "how to recognize a pattern found before; does not change the result (default: "
	    "%(default)s)");
	add(search,
	    choice("--automorphisms", "automorphisms",
	           names_of(mining::automorphism_sources, mining::automorphisms_name),
	           "canonical"),
	    "where a pattern's symmetries come from; does not change the result (default: "
	    "%(default)s)");
	add_mode_option(p);

	const std::string initial = "initial patterns";
	Option patterns = opt({"--initial-patterns"}, "pattern");
	patterns.metavar = "FILE";
	add(initial, patterns,
	    "start from the patterns in this file, or -, and find only patterns that "
	    "contain one of them (default: start from every single vertex and edge)");
	add_pattern_file_options(p, initial);

	const std::string results = "results";
	Option output = opt({"-o", "--output"}, "output");
	output.metavar = "FOLDER";
	add(results, output,
	    "search on the disk and save the results in this new folder (default: search "
	    "in memory and save nothing)");
	add(results,
	    choice("--save-instances", "save_instances",
	           names_of(mining::save_instances_choices, mining::save_instances_name),
	           "chosen"),
	    "which instances of the saved patterns to save (default: %(default)s)");
	add(results, opt({"--extension-graph"}, "extension_graph", true),
	    "save every pattern searched, not only the best, and which ones grow into "
	    "which");
	add(results, opt({"--combine"}, "combine", true),
	    "join the files that --save-instances all writes for each size");
	Option disk = number("--max-disk", "max_disk", "SIZE");
	disk.check = size_in_bytes;
	add(results, disk,
	    "the most that the folder may take up, such as 500MB or 20GB (default: 10GB, "
	    "or less if the disk has little space)");
	Option resume = opt({"--resume"}, "resume");
	resume.metavar = "FOLDER";
	add(results, resume,
	    "go on with the stopped run in this folder, without DATA; only --max-disk and "
	    "--max-size, or --max-patterns if one pattern is grown at a time, can be "
	    "changed");
	add(results, opt({"--theoretical"}, "theoretical", true),
	    "score by theoretical lengths, and print those");
	add_precision_option(p, results);
	add_type_options(p, "the data's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, false);
}

// The names of the options given that wanted accepts, as error messages show them.
template <typename Wanted>
std::vector<std::string> given(const Args& args, Wanted&& wanted) {
	Parser p("", "");
	configure(p);
	std::vector<std::string> out;
	if (args.get("input") && wanted("input")) {
		out.emplace_back("DATA");
	}
	for (const Option& o : p.options()) {
		const bool set =
		    o.flag ? args.flag(o.dest) : args.get(o.dest) != o.default_value;
		if (set && wanted(o.dest)) {
			out.push_back(o.names.back());
		}
	}
	return out;
}

bool contains(const std::vector<std::string>& names, const std::string& name) {
	return std::find(names.begin(), names.end(), name) != names.end();
}

std::optional<int> small(const Args& args, const std::string& dest) {
	const auto text = args.get(dest);
	if (!text) {
		return std::nullopt;
	}
	return static_cast<int>(
	    std::min(std::stoull(*text),
		         static_cast<unsigned long long>(std::numeric_limits<int>::max())));
}

// -- interrupting -------------------------------------------------------------------

struct Interrupted {};

volatile std::sig_atomic_t interrupted = 0;

extern "C" void on_interrupt(int /*signal*/) {
	interrupted = 1;
	std::signal(SIGINT, SIG_DFL); // a second Ctrl-C ends the program at once
}

// Lets Ctrl-C end a search with a message, while it lives.
class Interruptible {
public:
	Interruptible() {
		interrupted = 0;
		before_ = std::signal(SIGINT, on_interrupt);
		set_interrupt_check([] {
			if (interrupted != 0) {
				throw Interrupted{};
			}
		});
	}
	~Interruptible() {
		set_interrupt_check(nullptr);
		std::signal(SIGINT, before_ == SIG_ERR ? SIG_DFL : before_);
	}
	Interruptible(const Interruptible&) = delete;
	Interruptible& operator=(const Interruptible&) = delete;

private:
	void (*before_)(int);
};

// -- running ------------------------------------------------------------------------

MiningResult search(const Args& args, Streams& s) {
	std::optional<std::uint64_t> max_disk;
	if (const auto text = args.get("max_disk")) {
		max_disk = std::stoull(*text);
	}
	if (const auto folder = args.get("resume")) {
		const auto extra = given(
		    args, [](const std::string& dest) { return !contains(with_resume, dest); });
		if (!extra.empty()) {
			throw MiningError(extra[0] + " cannot be given with --resume: the folder "
			                             "has the data and the settings");
		}
		return mining::resume(*folder, small(args, "max_size"), max_disk, {},
		                      small(args, "max_patterns"));
	}
	if (!args.get("input")) {
		throw MiningError("give a DATA file, or --resume with a folder");
	}
	if (!args.get("output")) {
		const auto extra = given(
		    args, [](const std::string& dest) { return contains(with_output, dest); });
		if (!extra.empty()) {
			throw MiningError(extra[0] + " needs a folder to save to; add --output");
		}
	}
	if (args.get("beam_width") && *args.get("search") != "beam") {
		throw MiningError("--beam-width needs --search beam");
	}
	const std::string by = *args.get("search");
	if (args.get("max_patterns") &&
	    !mining::one_at_a_time(mining::search_from_name(by))) {
		throw MiningError(
		    "--max-patterns needs --search best-first, depth-first or random");
	}
	if (by != "random") {
		for (const std::string dest : {"draws", "seed"}) {
			if (args.get(dest)) {
				throw MiningError("--" + dest + " needs --search random");
			}
		}
	}
	if (args.get("rescore") && *args.get("selection") != "two-stage") {
		throw MiningError("--rescore needs --selection two-stage");
	}
	if (!args.get("pattern")) {
		const auto extra = given(args, [](const std::string& dest) {
			return dest.rfind("pattern_", 0) == 0;
		});
		if (!extra.empty()) {
			throw MiningError(extra[0] + " needs --initial-patterns");
		}
	}
	const Inputs inputs = read_data_and_patterns(args, s, true);

	mining::Settings settings;
	settings.graph_type = inputs.type;
	for (const auto& item : inputs.patterns) {
		settings.initial_patterns.push_back(item.second);
	}
	settings.top_k = *small(args, "top");
	settings.max_size = small(args, "max_size");
	settings.min_instances = *small(args, "min_instances");
	settings.min_graphs = *small(args, "min_graphs");
	settings.duplicates = mining::duplicates_from_name(*args.get("duplicates"));
	settings.automorphisms =
	    mining::automorphisms_from_name(*args.get("automorphisms"));
	settings.selection = mining::selection_from_name(*args.get("selection"));
	settings.mode = compression::mode_from_name(*args.get("mode"));
	settings.config = config_from_args(args);
	settings.theoretical = args.flag("theoretical");
	settings.save_instances =
	    mining::save_instances_from_name(*args.get("save_instances"));
	settings.extension_graph = args.flag("extension_graph");
	settings.combine = args.flag("combine");
	settings.max_disk = max_disk;
	settings.search = mining::search_from_name(by);
	settings.beam_width = small(args, "beam_width");
	settings.rescore = small(args, "rescore");
	settings.max_patterns = small(args, "max_patterns");
	settings.draws = small(args, "draws");
	if (const auto text = args.get("seed")) {
		settings.seed = std::stoull(*text);
	}
	std::string output = args.get("output").value_or("");
	if (output.empty() && args.get("output")) {
		output = "."; // an empty path is the current folder, as in Python
	}
	// One graph is saved as a graph, not as a dataset of one.
	const Dataset& graphs = inputs.data;
	const Dataset data = graphs.size() > 1
	                         ? Dataset(std::vector<Graph>(graphs.begin(), graphs.end()),
	                                   inputs.label_maps)
	                         : Dataset(graphs[0], inputs.label_maps);
	return mining::mine(data, settings, {}, output);
}

int run(const Args& args, Streams& s) {
	const std::string resumed = args.get("resume").value_or("");
	const std::string folder =
	    resumed.empty() ? args.get("output").value_or("") : resumed;
	MiningResult result;
	try {
		const Interruptible interruptible;
		result = search(args, s);
	} catch (const Interrupted&) {
		throw MiningError("interrupted" +
		                  (folder.empty() ? "" : "; go on with --resume " + folder));
	}
	for (const std::string& warning : result.warnings) {
		s.err << s.prog << ": warning: " << warning << "\n";
	}
	const bool theoretical = result.origin->settings.theoretical;
	const int precision = std::stoi(*args.get("precision"));
	s.out << "L(D) = "
	      << detail::format_fixed(result.uncompressed, theoretical ? precision : 0)
	      << "\n";
	if (result.patterns.empty()) {
		s.out << "no pattern saves bits\n";
	} else {
		for (const std::string& line :
		     pattern_table(result.patterns, theoretical, precision, true,
		                   result.origin->data->size() > 1)) {
			s.out << line << "\n";
		}
	}
	s.out << "searched up to size " << result.largest_size << ": " << result.stopped
	      << "\n";
	if (result.complete && !result.exhaustive()) {
		s.out << "beam width " << *result.origin->settings.beam_width
		      << ": other patterns were not extended and may be better\n";
	}
	if (!folder.empty() && !result.complete) {
		const bool most = result.stopped.rfind("it reached max_patterns", 0) == 0;
		s.out << "go on with: itgm mine --resume " << folder
		      << (most ? " --max-patterns N\n" : " --max-disk SIZE\n");
	}
	return 0;
}

// Whether text is a decimal number such as 12, 1.5, .5 or 1e3, with "_" between digits
// as Python allows.
bool is_number(const std::string& text) {
	std::size_t i = 0;
	const auto digits = [&] {
		const std::size_t start = i;
		while (
		    i < text.size() &&
		    (detail::is_digits(text.substr(i, 1)) ||
			 (text[i] == '_' && i > start && detail::is_digits(text.substr(i - 1, 1)) &&
			  i + 1 < text.size() && detail::is_digits(text.substr(i + 1, 1))))) {
			++i;
		}
		return i > start;
	};
	const auto sign = [&] {
		if (i < text.size() && (text[i] == '+' || text[i] == '-')) {
			++i;
		}
	};
	sign();
	bool some = digits();
	if (i < text.size() && text[i] == '.') {
		++i;
		some = digits() || some;
	}
	if (some && i < text.size() && text[i] == 'E') {
		++i;
		sign();
		some = digits();
	}
	return some && i == text.size();
}

} // namespace

std::string size_in_bytes(const std::string& text) {
	std::string number(detail::strip(text));
	std::transform(number.begin(), number.end(), number.begin(), [](unsigned char c) {
		return static_cast<char>(c >= 'a' && c <= 'z' ? c - 'a' + 'A' : c);
	});
	double unit = 1;
	const std::pair<const char*, double> units[] = {
	    {"KB", 1e3}, {"MB", 1e6}, {"GB", 1e9}, {"TB", 1e12}};
	for (const auto& [name, size] : units) {
		if (number.size() >= 2 && number.substr(number.size() - 2) == name) {
			unit = size;
			number = std::string(detail::strip(number.substr(0, number.size() - 2)));
			break;
		}
	}
	double value = 0;
	if (is_number(number)) {
		value =
		    unit * std::strtod(detail::replace_all(number, "_", "").c_str(), nullptr);
	}
	if (!(value >= 1 && value <= std::numeric_limits<double>::max())) {
		throw UsageError("expected a size such as 2000000, 500MB or 20GB, got " +
		                 detail::py_repr(text));
	}
	constexpr std::uint64_t most = std::numeric_limits<std::uint64_t>::max();
	return std::to_string(
	    value >= 18446744073709551615.0 ? most : static_cast<std::uint64_t>(value));
}

std::vector<std::string> pattern_table(const std::vector<MinedPattern>& patterns,
                                       bool theoretical, int precision, bool ranks,
                                       bool collection) {
	std::vector<std::string> header = {"pattern", "size",  "instances", "L(H)",
	                                   "L(D|H)",  "total", "saved"};
	if (collection) {
		header.insert(header.begin() + 3, "graphs");
	}
	std::vector<std::vector<std::string>> rows;
	for (const MinedPattern& p : patterns) {
		std::vector<std::string> row = {std::to_string(p.id), std::to_string(p.size),
		                                std::to_string(p.num_instances)};
		if (collection) {
			row.push_back(std::to_string(p.num_graphs));
		}
		for (double x : {p.pattern_length, p.data_length, p.mdl(), p.bits_saved()}) {
			row.push_back(detail::format_fixed(x, theoretical ? precision : 0));
		}
		rows.push_back(std::move(row));
	}
	const auto any = [&](const auto& test) {
		return std::any_of(patterns.begin(), patterns.end(), test);
	};
	if (any([](const MinedPattern& p) { return p.importance.has_value(); })) {
		header.emplace_back("importance");
		for (std::size_t i = 0; i < rows.size(); ++i) {
			char text[32];
			std::snprintf(text, sizeof text, "%.6g",
			              patterns[i].importance.value_or(0));
			rows[i].emplace_back(text);
		}
	}
	if (any([](const MinedPattern& p) { return p.hidden; })) {
		header.emplace_back("hidden");
		for (std::size_t i = 0; i < rows.size(); ++i) {
			rows[i].emplace_back(patterns[i].hidden ? "yes" : "no");
		}
	}
	rows.insert(rows.begin(), header);
	if (ranks) {
		for (std::size_t i = 0; i < rows.size(); ++i) {
			rows[i].insert(rows[i].begin(), i == 0 ? "rank" : std::to_string(i));
		}
	}
	return table(rows);
}

Command mine_command() {
	return {
	    "mine",
	    "Find the patterns that compress a data graph or a collection best.\n\n"
	    "Every connected pattern is grown one edge or label at a time and scored by\n"
	    "L(H) + L(D|H), as itgm score does. The best ones are printed, next to L(D), "
	    "if\n"
	    "they save bits. With --search beam only the best patterns of each size are "
	    "grown\n"
	    "further, which is faster but can miss better ones. Without --max-size the "
	    "search\n"
	    "stops by itself before a size that may not fit. With --search best-first,\n"
	    "depth-first or random one pattern is grown at a time, and the search stops\n"
	    "after --max-patterns; large patterns are reached early. With "
	    "--initial-patterns\n"
	    "only patterns that contain one of those in a file are searched. DATA with "
	    "several\n"
	    "graphs is searched as a whole, unless --graph picks one. With --output the\n"
	    "search uses the disk and saves its results to a new folder, which itgm "
	    "results\n"
	    "reads; a run that was stopped goes on with --resume.\n",
	    configure, run};
}

} // namespace itgm::cli

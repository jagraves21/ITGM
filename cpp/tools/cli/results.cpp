#include <algorithm>
#include <functional>
#include <limits>
#include <ostream>
#include <tuple>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/native.hpp"
#include "itgm/mining/saved.hpp"

#include "cli/command.hpp"
#include "cli/mining.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

using mining::MinedPattern;
using mining::Run;
using mining::SaveInstances;

namespace {

// -- options ------------------------------------------------------------------------

void folder_argument(Parser& p) {
	p.add(Positional{"folder", "FOLDER", "the results folder"});
}

void pattern_argument(Parser& p) {
	folder_argument(p);
	Positional pattern{"pattern", "ID", "a pattern's ID"};
	pattern.check = check_count;
	p.add(pattern);
}

Option limit_option(const std::string& help) {
	Option o = opt({"--limit"}, "limit");
	o.metavar = "N";
	o.check = check_count;
	o.help = help;
	return o;
}

int pattern_id(const Args& args) {
	const std::uint64_t id = std::stoull(*args.get("pattern"));
	return static_cast<int>(
	    std::min<std::uint64_t>(id, std::numeric_limits<int>::max()));
}

// -- the actions --------------------------------------------------------------------

void print_lines(const std::vector<std::string>& lines, Streams& s) {
	for (const std::string& line : lines) {
		s.out << line << "\n";
	}
}

int info(const Args& args, Streams& s) {
	Run run(*args.get("folder"));
	std::string state = run.state();
	if (state != "running") {
		state += ": " + run.stopped();
	} else if (run.unfinished()) {
		state = "not finished; it can be resumed";
	}
	std::vector<std::vector<std::string>> rows = {
	    {"state", state},
	    {"run number", detail::hex(run.number())},
	    {"L(D)", run.settings().theoretical
	                 ? detail::float_repr(run.uncompressed())
	                 : detail::format_fixed(run.uncompressed(), 0)},
	    {"patterns saved", std::to_string(run.size())}};
	if (run.collection()) {
		rows.push_back({"graphs", std::to_string(run.dataset()->size())});
	}
	for (const auto& [name, value] : run.settings().values()) {
		rows.push_back({detail::replace_all(name, "-", " "), value});
	}
	print_lines(table(rows), s);
	s.out << "\n";
	rows = {{"size", "patterns", "instances"}};
	for (std::size_t i = 0; i < run.sizes().size(); ++i) {
		rows.push_back({std::to_string(i), std::to_string(run.sizes()[i].patterns),
		                std::to_string(run.sizes()[i].instances)});
	}
	print_lines(table(rows), s);
	return 0;
}

// Whether a comes before b.
using Before = std::function<bool(const MinedPattern& a, const MinedPattern& b)>;

const std::vector<std::pair<std::string, Before>>& sorts() {
	const auto by = [](auto key) -> Before {
		return [key](const MinedPattern& a, const MinedPattern& b) {
			return key(a) < key(b);
		};
	};
	static const std::vector<std::pair<std::string, Before>> all = {
	    {"importance", by([](const MinedPattern& p) {
		     return std::make_tuple(-p.importance.value_or(0), p.mdl(), p.size, p.id);
	     })},
	    {"saved", by([](const MinedPattern& p) {
		     return std::make_tuple(-p.bits_saved(), p.size, p.id);
	     })},
	    {"total", by([](const MinedPattern& p) {
		     return std::make_tuple(p.mdl(), p.size, p.id);
	     })},
	    {"size",
		 by([](const MinedPattern& p) { return std::make_tuple(p.size, p.id); })},
	    {"instances", by([](const MinedPattern& p) {
		     return std::make_tuple(
		         std::numeric_limits<std::size_t>::max() - p.num_instances, p.id);
	     })},
	    {"id", by([](const MinedPattern& p) { return p.id; })},
	};
	return all;
}

void configure_list(Parser& p) {
	folder_argument(p);
	Option sort = opt({"--sort"}, "sort");
	for (const auto& item : sorts()) {
		sort.choices.push_back(item.first);
	}
	sort.help = "the order; importance, saved and instances put the most first "
	            "(default: importance if the search had a function for it, otherwise "
	            "saved)";
	p.add(sort);
	p.add(limit_option("print only the first N"));
	add_precision_option(p, "");
}

int list(const Args& args, Streams& s) {
	Run run(*args.get("folder"));
	const bool ranked = run.settings().importance;
	const std::string name = args.get("sort").value_or(ranked ? "importance" : "saved");
	if (name == "importance" && !ranked) {
		throw MiningError("the search had no importance function to sort by");
	}
	const auto sort =
	    std::find_if(sorts().begin(), sorts().end(),
		             [&](const auto& item) { return item.first == name; });
	std::vector<MinedPattern> patterns = run.patterns();
	std::sort(patterns.begin(), patterns.end(), sort->second);
	if (const auto limit = args.get("limit")) {
		patterns.resize(std::min<std::uint64_t>(patterns.size(), std::stoull(*limit)));
	}
	print_lines(pattern_table(patterns, run.settings().theoretical,
	                          std::stoi(*args.get("precision")), false,
	                          run.collection()),
	            s);
	return 0;
}

void configure_show(Parser& p) {
	pattern_argument(p);
	Option limit = limit_option("how many instances to print (default: %(default)s)");
	limit.default_value = "10";
	p.add(limit);
	add_precision_option(p, "");
}

int show(const Args& args, Streams& s) {
	Run run(*args.get("folder"));
	const MinedPattern p = run.pattern(pattern_id(args));
	print_lines(pattern_table({p}, run.settings().theoretical,
	                          std::stoi(*args.get("precision")), false,
	                          run.collection()),
	            s);
	const std::string graph = io::format_dataset(*p.graph);
	s.out << "\n" << graph.substr(graph.find("\ngraph ") + 1);
	if (run.settings().extension_graph) {
		s.out << "\n";
		for (const auto& [name, ids] : {std::pair("parents", run.parents(p.id)),
		                                std::pair("children", run.children(p.id))}) {
			s.out << name << ": "
			      << (ids.empty() ? "none" : detail::join_ints(ids, " ")) << "\n";
		}
	}
	const SaveInstances saved = run.settings().save_instances;
	if (saved == SaveInstances::none && !run.unfinished()) {
		return 0;
	}
	const bool all = saved == SaveInstances::all;
	const mining::InstanceList found = all ? run.instances(p.id) : run.chosen(p.id);
	const auto shown = static_cast<std::size_t>(
	    std::min<std::uint64_t>(found.size(), std::stoull(*args.get("limit"))));
	s.out << "\n"
	      << (all ? "instances" : "chosen instances") << " (" << shown << " of "
	      << found.size() << "):\n";
	std::vector<compression::Instance> first;
	for (std::size_t i = 0; i < shown; ++i) {
		first.push_back(found[i]);
	}
	const auto by_graph = run.joined()->split(first);
	for (std::size_t i = 0; i < by_graph.size(); ++i) {
		if (run.collection() && !by_graph[i].empty()) {
			s.out << "graph " << i << "\n";
		}
		for (const compression::Instance& x : by_graph[i]) {
			s.out << "i " << detail::join_ints(x.vertices, " ");
			if (!x.edges.empty()) {
				s.out << " : " << detail::join_ints(x.edges, " ");
			}
			s.out << "\n";
		}
	}
	return 0;
}

void configure_export(Parser& p) {
	pattern_argument(p);
	Option output = opt({"-o", "--output"}, "output");
	output.metavar = "NAME";
	output.help = "write NAME.itgm, NAME.instances and, with label names, NAME.labels "
	              "(default: pattern-ID)";
	p.add(output);
	Option instances = opt({"--instances"}, "instances");
	instances.choices = {"chosen", "all"};
	instances.help = "which instances (default: all if they were saved)";
	p.add(instances);
}

int export_files(const Args& args, Streams& s) {
	Run run(*args.get("folder"));
	const int id = pattern_id(args);
	std::optional<bool> every;
	if (const auto instances = args.get("instances")) {
		every = *instances == "all";
	}
	std::string path = args.get("output").value_or("");
	if (path.empty()) {
		path = "pattern-" + std::to_string(id);
	}
	for (const auto& file : run.export_pattern(id, path, every)) {
		s.out << file.string() << "\n";
	}
	return 0;
}

int combine(const Args& args, Streams& s) {
	s.out << (mining::combine_run(*args.get("folder"))
	              ? "combined into all.instances.bin\n"
				  : "nothing to combine\n");
	return 0;
}

int check(const Args& args, Streams& s) {
	const auto problems = mining::check_run(*args.get("folder"));
	if (problems.empty()) {
		s.out << "no problems found\n";
		return 0;
	}
	for (std::size_t i = 0; i + 1 < problems.size(); ++i) {
		s.err << s.prog << ": error: " << problems[i] << "\n";
	}
	throw MiningError(problems.back());
}

} // namespace

Command results_command() {
	Command c{
	    "results",
	    "Read the results folder that itgm mine --output wrote.\n\n"
	    "info prints the settings, the sizes that were searched and how many patterns "
	    "and\n"
	    "instances each had. list prints a table of the saved patterns. show prints "
	    "one\n"
	    "pattern: its graph, scores, parents and children, and its first instances.\n"
	    "export writes a pattern and its instances to files for the other commands.\n"
	    "combine joins the files with every instance into one. check compares every\n"
	    "checksum and makes sure that the files belong together.\n\n"
	    "All but combine also read the folder of a run that was stopped.\n",
	    nullptr, nullptr};
	c.actions = {
	    {"info", "Print the settings and the sizes that were searched.",
		 folder_argument, info},
	    {"list", "Print a table of the saved patterns.", configure_list, list},
	    {"show", "Print one pattern.", configure_show, show},
	    {"export", "Write a pattern and its instances to files.", configure_export,
		 export_files},
	    {"combine", "Join the files with every instance into one.", folder_argument,
		 combine},
	    {"check", "Check every checksum, and that the files belong together.",
		 folder_argument, check},
	};
	return c;
}

} // namespace itgm::cli

#include "itgad/cli.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <limits>
#include <optional>
#include <ostream>
#include <utility>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/mining/saved.hpp"
#include "itgm/version.hpp"

#include "cli/args.hpp"
#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/options.hpp"
#include "cli/patterns.hpp"
#include "itgad/anomalies.hpp"
#include "itgad/errors.hpp"

namespace itgad::cli {

using namespace itgm::cli;
using itgm::Edge;
using itgm::Graph;
using itgm::IntSet;
using itgm::LabelMaps;
using itgm::Part;
namespace text = itgm::detail;

namespace {

const char* const description =
    "Look for anomalies: the places where a graph almost follows a pattern.\n"
    "\n"
    "This is the second of two steps. First, itgm mine finds the pattern that "
    "compresses the\n"
    "data best and saves it in a results folder:\n"
    "\n"
    "    itgm mine DATA --output FOLDER\n"
    "\n"
    "Then itgad reads the data and the best pattern, the norm, from that folder:\n"
    "\n"
    "    itgad FOLDER\n"
    "\n"
    "--pattern takes another pattern of the folder as the norm. With two files, itgad "
    "DATA\n"
    "NORM, any graph can be the norm.\n"
    "\n"
    "It prints the places where a label is another one or a part of the norm is "
    "missing,\n"
    "and the extra edges at the places that have the norm, the most anomalous first. "
    "The\n"
    "lowest score is the most anomalous: the cost of the changes times how often they\n"
    "occur. If the data has several graphs, graph says which one a place is in, "
    "counting\n"
    "from 0. Vertices and edges are numbered from 0, in file order. The vertices of a\n"
    "missing part are the norm's, and all others are the data's.\n"
    "\n"
    "The method is GBAD, graph-based anomaly detection, by William Eberle and "
    "Lawrence\n"
    "Holder (Intelligent Data Analysis 11(6), 2007). This is an independent "
    "implementation,\n"
    "not their software, which is called gbad. The costs and the score in bits are\n"
    "additions to their method.\n";

// -- options ------------------------------------------------------------------------

const std::vector<std::string> kinds = {"changed", "missing", "extra"};

// Each kind of change with its place in Costs.
const std::vector<std::pair<std::string, double Costs::*>>& costs() {
	static const std::vector<std::pair<std::string, double Costs::*>> all = {
	    {"vertex-label", &Costs::vertex_label},
	    {"edge-label", &Costs::edge_label},
	    {"missing-vertex", &Costs::missing_vertex},
	    {"missing-edge", &Costs::missing_edge},
	    {"extra-vertex", &Costs::extra_vertex},
	    {"extra-edge", &Costs::extra_edge}};
	return all;
}

std::string cost_names() {
	std::vector<std::string> names;
	for (const auto& item : costs()) {
		names.push_back(item.first);
	}
	return text::join(names, ", ");
}

// The kind and the number of a value of --cost, or nothing if it is not valid.
std::optional<std::pair<double Costs::*, double>> parse_cost(const std::string& value) {
	const auto equals = value.find('=');
	const std::string kind = value.substr(0, equals);
	const auto known =
	    std::find_if(costs().begin(), costs().end(),
		             [&](const auto& item) { return item.first == kind; });
	if (known == costs().end() || equals == std::string::npos) {
		return std::nullopt;
	}
	const std::string number = value.substr(equals + 1);
	const auto digits = number.find_first_not_of("0123456789");
	// Digits, or a point with digits after it, or both.
	const bool valid =
	    !number.empty() &&
	    (digits == std::string::npos ||
		 (number[digits] == '.' && digits + 1 < number.size() &&
		  number.find_first_not_of("0123456789", digits + 1) == std::string::npos));
	const double x = valid ? std::strtod(number.c_str(), nullptr) : 0;
	if (!(x > 0)) {
		return std::nullopt;
	}
	return std::pair{known->second, x};
}

std::string check_cost(const std::string& value) {
	if (!parse_cost(value)) {
		throw UsageError("expected KIND=X, where KIND is one of " + cost_names() +
		                 " and X is a number above 0, got " + text::py_repr(value));
	}
	return value;
}

void configure(Parser& p) {
	p.add([] {
		Option o = opt({"--version"}, "version", true);
		o.help = "show program's version number and exit";
		return o;
	}());
	add_input_options(p, "DATA", "results folder of itgm mine, or data graph file");
	add_graph_option(p);
	p.add(Positional{"pattern", "NORM",
	                 "graph file of the norm, if DATA is a graph file", false, true});
	const auto option = [&p](const std::string& group, Option o,
	                         const std::string& help) {
		o.group = group;
		o.help = help;
		p.add(std::move(o));
	};
	Option o = opt({"--pattern"}, "pattern_id");
	o.metavar = "ID";
	o.check = check_count;
	option("norm", o,
	       "the pattern of the results folder to use (default: the best one)");
	add_pattern_file_options(p, "norm");

	o = opt({"--kind"}, "kind");
	o.choices = kinds;
	o.repeat = true;
	option("search", o,
	       "look only for this kind of anomaly; can be repeated (default: all)");
	o = opt({"--max-changes"}, "max_changes");
	o.metavar = "N";
	o.check = check_count;
	o.default_value = "1";
	option("search", o,
	       "how many labels and edges of the norm may differ (default: %(default)s)");
	option("search", opt({"--overlap"}, "overlap", true),
	       "keep the places that share a vertex with one that has the norm");
	add_find_option(p, "search");

	o = opt({"--score"}, "score");
	o.choices = {"cost", "bits"};
	o.default_value = "cost";
	option("scores", o,
	       "multiply the frequency by the cost or by the length in bits "
	       "(default: %(default)s)");
	o = opt({"--cost"}, "cost");
	o.metavar = "KIND=X";
	o.check = check_cost;
	o.repeat = true;
	option("scores", o,
	       "what a kind of change costs, by default 1; less makes it more anomalous. "
	       "KIND is " +
	           cost_names() + "; can be repeated");
	option("scores", opt({"--theoretical"}, "theoretical", true),
	       "do not round lengths up to whole bits");
	o = opt({"--top"}, "top");
	o.metavar = "N";
	o.check = check_count;
	o.default_value = "10";
	option("scores", o, "print only the first N of each list (default: %(default)s)");
}

Options options_from(const Args& args) {
	const auto whole = [&](const std::string& name) {
		return static_cast<int>(std::min<std::uint64_t>(
		    std::stoull(*args.get(name)), std::numeric_limits<int>::max()));
	};
	Options out;
	out.max_changes = whole("max_changes");
	for (const std::string& value : args.list("cost")) {
		const auto cost = parse_cost(value);
		out.costs.*(cost->first) = cost->second;
	}
	out.score = *args.get("score") == "bits" ? Score::bits : Score::cost;
	out.overlap = args.flag("overlap");
	out.theoretical = args.flag("theoretical");
	out.limit = std::stoull(*args.get("max_instances"));
	const auto& chosen = args.list("kind");
	const auto wants = [&](const std::string& kind) {
		return chosen.empty() ||
		       std::find(chosen.begin(), chosen.end(), kind) != chosen.end();
	};
	out.changed = wants("changed");
	out.missing = wants("missing");
	out.extra = wants("extra");
	return out;
}

// -- reading ------------------------------------------------------------------------

struct Input {
	std::string what; // what the norm is
	itgm::Dataset data;
	Graph norm;
	LabelMaps maps;
};

// The data and the norm of a results folder.
Input from_folder(const Args& args) {
	const std::string path = *args.get("input");
	if (path == stdio ||
	    (std::filesystem::exists(path) && !std::filesystem::is_directory(path))) {
		throw AnomalyError(
		    "give a results folder of itgm mine, or a data graph and a norm");
	}
	itgm::mining::Run run(path);
	std::optional<itgm::mining::MinedPattern> best;
	if (const auto id = args.get("pattern_id")) {
		best = run.pattern(static_cast<int>(std::min<std::uint64_t>(
		    std::stoull(*id), std::numeric_limits<int>::max())));
	} else {
		for (const auto& p : run.top()) {
			if (p.graph->num_edges() > 0) {
				best = p;
				break;
			}
		}
		if (!best) {
			throw AnomalyError("the folder has no pattern with an edge");
		}
	}
	return {"pattern " + std::to_string(best->id), *run.dataset(), *best->graph,
	        run.dataset()->label_maps()};
}

// The data and the norm of two graph files.
Input from_files(const Args& args, Streams& s) {
	if (args.get("pattern_id")) {
		throw AnomalyError("--pattern needs a results folder, not two files");
	}
	const std::string path = *args.get("pattern");
	if (*args.get("input") == stdio && path == stdio) {
		throw itgm::GraphError("only one of DATA and NORM can be - (standard input)");
	}
	const itgm::Dataset source = read_input(args, s);
	const auto index = args.get("graph");
	const itgm::Dataset data = index ? itgm::Dataset(one_graph(source, index)) : source;
	const IndexedGraphs norms =
	    read_patterns(path, args, s, source.alphabets(), source.label_maps());
	return {path, data, one_pattern(norms), source.label_maps()};
}

// -- printing -----------------------------------------------------------------------

std::string number(double x) {
	const std::string whole = text::format_fixed(x, 0);
	if (std::strtod(whole.c_str(), nullptr) == x) {
		return whole;
	}
	std::array<char, 32> out{};
	std::snprintf(out.data(), out.size(), "%.6g", x);
	return out.data();
}

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

// Prints graphs and changes with the names of the labels, where they have any.
class Printer {
public:
	explicit Printer(const Input& input) : input_(input) {}

	// The norm's lines as in a .itgm file, but with names.
	std::string norm() const {
		std::string out;
		for (int v = 0; v < input_.norm.num_vertices(); ++v) {
			const std::string names =
			    labels(Part::vertex, vertex_labels(input_.norm, v));
			out += "v " + std::to_string(v) + (names.empty() ? "" : " " + names) + "\n";
		}
		for (const Edge& e : input_.norm.edges()) {
			out += (e.is_directed() ? "d " : "u ") + edge(e) + "\n";
		}
		return out;
	}

	// A list of anomalies as a table.
	void anomalies(const std::string& title, const std::vector<Anomaly>& all,
	               std::uint64_t top, std::ostream& out) const {
		const auto shown =
		    static_cast<std::size_t>(std::min<std::uint64_t>(top, all.size()));
		out << "\n" << title << " (" << shown << " of " << all.size() << ")\n";
		if (shown == 0) {
			return;
		}
		const bool several = input_.data.size() > 1;
		std::vector<std::vector<std::string>> rows = {
		    {"score", "kind", "frequency", "cost", "bits"}};
		if (several) {
			rows[0].emplace_back("graph");
		}
		rows[0].insert(rows[0].end(), {"vertices", "changes"});
		for (std::size_t i = 0; i < shown; ++i) {
			const Anomaly& a = all[i];
			std::vector<std::string> vertices, changes;
			for (int v : a.vertices) {
				vertices.push_back(v < 0 ? "-" : std::to_string(v));
			}
			for (const Change& c : a.changes) {
				changes.push_back(change(a, c));
			}
			std::vector<std::string> row = {number(a.score), a.kind(),
			                                std::to_string(a.frequency), number(a.cost),
			                                number(a.bits)};
			if (several) {
				row.push_back(std::to_string(a.graph));
			}
			row.push_back(text::join(vertices, " "));
			row.push_back(text::join(changes, "; "));
			rows.push_back(std::move(row));
		}
		for (const std::string& line : table(rows)) {
			out << line << "\n";
		}
	}

private:
	static const IntSet& vertex_labels(const Graph& g, int v) {
		return g.vertex_labels()[at(v)];
	}

	std::string label(Part part, int x) const {
		const itgm::LabelMap* names = input_.maps.get(part);
		return names && at(x) < names->size() ? names->name(x) : std::to_string(x);
	}

	std::string labels(Part part, const IntSet& set) const {
		std::vector<std::string> out;
		for (int x : set) {
			out.push_back(label(part, x));
		}
		return text::join(out, " ");
	}

	std::string vertex(const Graph& g, int v) const {
		const std::string names = labels(Part::vertex, vertex_labels(g, v));
		return "vertex " + std::to_string(v) + (names.empty() ? "" : " : " + names);
	}

	std::string edge(const Edge& e) const {
		std::string out = e.is_directed() ? text::join_ints(e.tail(), " ") + " -> " +
		                                        text::join_ints(e.head(), " ")
		                                  : text::join_ints(e.vertices(), " ");
		if (!e.labels().empty()) {
			out += " : " + labels(e.part(), e.labels());
		}
		return out;
	}

	std::string numbered_edge(const Graph& g, int e) const {
		return "edge " + std::to_string(e) + " (" + edge(g.edges()[at(e)]) + ")";
	}

	std::string change(const Anomaly& a, const Change& c) const {
		std::string what;
		Part part = Part::vertex;
		switch (c.kind) {
		case ChangeKind::missing_vertex:
			return "missing " + vertex(input_.norm, c.where);
		case ChangeKind::missing_edge:
			return "missing " + numbered_edge(input_.norm, c.where);
		case ChangeKind::extra_vertex:
			return "extra " + vertex(input_.data[a.graph], c.where);
		case ChangeKind::extra_edge:
			return "extra " + numbered_edge(input_.data[a.graph], c.where);
		case ChangeKind::vertex_label:
			what = "vertex " + std::to_string(a.vertices[at(c.where)]);
			break;
		case ChangeKind::edge_label:
			what = "edge " + std::to_string(a.edges[at(c.where)]);
			part = input_.norm.edges()[at(c.where)].part();
			break;
		}
		const std::string wanted = label(part, c.label.value_or(0));
		return c.found ? what + " is " + label(part, *c.found) + ", not " + wanted
		               : what + " has no " + wanted;
	}

	const Input& input_;
};

int run(const Args& args, Streams& s) {
	if (args.flag("version")) {
		s.out << "itgad " << itgm::version() << "\n";
		return 0;
	}
	const Input input = args.get("pattern") ? from_files(args, s) : from_folder(args);
	const Options options = options_from(args);
	Findings found;
	try {
		found = find_anomalies(input.data, input.norm, options);
	} catch (const std::runtime_error& exc) {
		const std::string message = exc.what();
		if (message.find("more than") == std::string::npos) {
			throw;
		}
		throw AnomalyError(message + "; raise --max-instances");
	}
	const Printer printer(input);
	std::string places = std::to_string(found.num_instances) +
	                     (found.num_instances == 1 ? " place" : " places");
	if (input.data.size() > 1) {
		places += " in " + std::to_string(found.num_graphs) + " of " +
		          std::to_string(input.data.size()) + " graphs";
	}
	int vertices = 0;
	for (const Graph& g : input.data) {
		vertices += g.num_vertices();
	}
	for (const std::string& line :
	     table({{"norm", input.what},
	            {"found in", places},
	            {"covers", std::to_string(found.num_covered) + " of " +
	                           std::to_string(vertices) + " vertices"}})) {
		s.out << line << "\n";
	}
	s.out << "\n" << printer.norm();
	const std::uint64_t top = std::stoull(*args.get("top"));
	if (options.score == Score::bits) {
		printer.anomalies("anomalies", found.by_bits(), top, s.out);
		return 0;
	}
	if (options.changed || options.missing) {
		printer.anomalies("changed and missing parts", found.anomalies, top, s.out);
	}
	if (options.extra) {
		printer.anomalies("extra parts", found.extras, top, s.out);
	}
	return 0;
}

} // namespace

int main(const std::vector<std::string>& args, std::istream& in, std::ostream& out,
         std::ostream& err) {
	Streams s{in, out, err};
	if (!args.empty() && args[0] == "--version") {
		out << "itgad " << itgm::version() << "\n";
		return 0;
	}
	return execute({"itgad", description, configure, run}, "itgad", "itgad", args, s);
}

} // namespace itgad::cli

#include "cli/patterns.hpp"

#include <algorithm>

#include "itgm/errors.hpp"
#include "itgm/io/instances.hpp"

#include "cli/formats.hpp"

namespace itgm::cli {

using compression::InstanceLists;
using compression::Mode;

// -- options ------------------------------------------------------------------------

void add_pattern_file_options(Parser& p, const std::string& group) {
	Option from = opt({"--pattern-from"}, "pattern_from");
	from.choices = format_names(false);
	from.metavar = "FORMAT";
	from.help = "pattern file's format, as for --from (default: from the extension)";
	from.group = group;
	p.add(from);
	Option labels = opt({"--pattern-labels"}, "pattern_labels");
	labels.metavar = "FILE";
	labels.help =
	    "label names for an itgm pattern (default: the .labels file beside it)";
	labels.group = group;
	p.add(labels);
	Option graph = opt({"--pattern-graph"}, "pattern_graph");
	graph.metavar = "I";
	graph.help = "use only graph I of a pattern file with several, counting from 0";
	graph.group = group;
	graph.check = check_int;
	p.add(graph);
}

void add_data_and_pattern(Parser& p) {
	add_input_options(p, "DATA", "data graph file, TU dataset folder, or -");
	add_graph_option(p);
	p.add(Positional{"pattern", "PATTERN", "pattern graph file, or -", false});
	add_pattern_file_options(p, "pattern");
}

void add_mode_option(Parser& p, const std::vector<std::string>& more) {
	Option mode = opt({"--mode"}, "mode");
	for (Mode m : compression::modes) {
		mode.choices.emplace_back(mode_name(m));
	}
	mode.choices.insert(mode.choices.end(), more.begin(), more.end());
	mode.default_value = mode_name(Mode::lossless);
	mode.help = "how to compress (default: %(default)s)";
	p.add(mode);
}

void add_find_option(Parser& p, const std::string& group) {
	Option most = opt({"--max-instances"}, "max_instances");
	most.metavar = "N";
	most.default_value = std::to_string(compression::find_limit);
	most.help = "stop with an error if the pattern has more instances "
	            "(default: %(default)s)";
	most.group = group;
	most.check = check_count;
	p.add(most);
}

void add_instance_options(Parser& p) {
	const std::string g = "instances";
	p.describe_group(g, "By default every instance of the pattern is found, and "
	                    "disjoint ones that make L(D|H) short are chosen.");
	Option file = opt({"--instances"}, "instances");
	file.metavar = "FILE";
	file.help = "read the instances from an .instances file instead of finding them";
	file.group = g;
	p.add(file);
	add_find_option(p, g);
	Option method = opt({"--method"}, "method");
	for (auto m : compression::methods) {
		method.choices.emplace_back(method_name(m));
	}
	method.default_value = method_name(compression::Method::auto_);
	method.help = "how to choose the instances (default: %(default)s)";
	method.group = g;
	p.add(method);
	Option objective = opt({"--objective"}, "objective");
	for (auto o : compression::objectives) {
		objective.choices.emplace_back(objective_name(o));
	}
	objective.default_value = objective_name(compression::Objective::length);
	objective.help =
	    "choose for the shortest length or the largest set (default: %(default)s)";
	objective.group = g;
	p.add(objective);
	Option limit = opt({"--limit"}, "limit");
	limit.metavar = "N";
	limit.help = "steps that the exact search may take";
	limit.group = g;
	limit.check = check_count;
	p.add(limit);
	Option all = opt({"--no-select"}, "no_select", true);
	all.help = "use every instance; an error if two overlap";
	all.group = g;
	p.add(all);
	Option save = opt({"--save-instances"}, "save_instances");
	save.metavar = "FILE";
	save.help = "write the instances used to an .instances file (- for stdout)";
	save.group = g;
	p.add(save);
}

// -- reading ------------------------------------------------------------------------

bool has_edges(const Graph& g, Part part) {
	return std::any_of(g.edges().begin(), g.edges().end(),
	                   [&](const Edge& e) { return e.part() == part; });
}

Graph one_graph(const Dataset& data, const std::optional<std::string>& index) {
	if (!index && data.size() > 1) {
		throw GraphError("the data has " + std::to_string(data.size()) +
		                 " graphs; pick one with --graph");
	}
	return select_graphs(data, index.value_or("0"))[0].second;
}

namespace {

bool has_edges(const Dataset& data, Part part) {
	return std::any_of(data.begin(), data.end(),
	                   [&](const Graph& g) { return cli::has_edges(g, part); });
}

// pattern as type t, labeling only the parts that t labels anew in data.
Graph view(const Graph& pattern, const Dataset& data, const Graph& viewed,
           const GraphType& t) {
	const GraphType was = data.minimal_type();
	const GraphType has = pattern.minimal_type();
	GraphType allowed = t;
	for (Part part : parts) {
		const bool vertices = part == Part::vertex;
		const bool unlabeled = has.labeling(part) == Labeling::none;
		if ((vertices || (has_edges(data, part) && cli::has_edges(pattern, part))) &&
		    unlabeled != (was.labeling(part) == Labeling::none)) {
			const std::string what =
			    vertices ? "vertices" : std::string(part_name(part)) + " edges";
			throw CompressionError("the pattern's " + what + " are " +
			                       (unlabeled ? "not labeled" : "labeled") +
			                       ", but the data's " +
			                       (unlabeled ? "are" : "are not"));
		}
		if (unlabeled) {
			allowed.set_labeling(part, Labeling::none);
		}
	}
	compression::check_pattern(pattern, viewed, allowed);
	return pattern.as_type(t);
}

} // namespace

IndexedGraphs read_patterns(const std::string& path, const Args& args, Streams& s,
                            const Alphabets& alphabets, const LabelMaps& label_maps) {
	const auto format = args.get("pattern_from");
	const Dataset patterns =
	    read_file(path, format, args.get("pattern_labels"), args, s);
	// These formats number names in order of appearance, so without the data's names
	// their numbers say nothing about the data's labels.
	if (detect(path, format).name != "itgm") {
		for (Part part : parts) {
			if (patterns.label_maps().get(part) && !label_maps.get(part)) {
				throw GraphError(std::string("the pattern's ") + part_name(part) +
				                 " labels have names but the data's do not, so they "
				                 "cannot be matched; give the data's names with "
				                 "--labels");
			}
		}
	}
	IndexedGraphs out;
	for (const auto& [i, pattern] :
	     select_graphs(patterns, args.get("pattern_graph"), "--pattern-graph")) {
		const Dataset single(pattern, patterns.label_maps());
		try {
			out.emplace_back(i, match_labels(single, alphabets, label_maps)[0]);
		} catch (const GraphError& exc) {
			const std::string which =
			    patterns.size() > 1 ? "pattern " + std::to_string(i) : "the pattern";
			throw GraphError(which + " does not fit the data: " + exc.what());
		}
	}
	return out;
}

Inputs read_data_and_patterns(const Args& args, Streams& s, bool collection) {
	const auto path = args.get("pattern");
	if (*args.get("input") == stdio && path == stdio) {
		throw GraphError("only one of DATA and PATTERN can be - (standard input)");
	}
	const Dataset source = read_input(args, s);
	const auto index = args.get("graph");
	const bool all = collection && !index;
	const Dataset data =
	    all ? Dataset(source.graphs()) : Dataset({one_graph(source, index)});
	if (all) {
		compression::check_labels(data);
	}
	const GraphType t =
	    type_from_args(args, data.minimal_type(), has_edges(data, Part::undirected));
	const auto given = args.get("alphabets");
	const Alphabets alphabets =
	    given ? parse_alphabets(*given) : code_alphabets(source, t);
	std::vector<Graph> viewed;
	for (const Graph& g : data) {
		const Graph typed = g.as_type(t);
		viewed.emplace_back(typed.num_vertices(), typed.edges(), typed.vertex_labels(),
		                    alphabets);
	}
	IndexedGraphs patterns;
	if (path) {
		patterns = read_patterns(*path, args, s, alphabets, source.label_maps());
	}
	for (auto& [i, pattern] : patterns) {
		try {
			pattern = view(pattern, data, viewed[0], t);
		} catch (const CompressionError& exc) {
			const std::string where =
			    patterns.size() > 1 ? "pattern " + std::to_string(i) + ": " : "";
			throw CompressionError(where + exc.what());
		}
	}
	return {Dataset(std::move(viewed)), t, source.label_maps(), std::move(patterns)};
}

const Graph& one_pattern(const IndexedGraphs& patterns) {
	if (patterns.size() > 1) {
		throw GraphError("the pattern file has " + std::to_string(patterns.size()) +
		                 " graphs; pick one with --pattern-graph");
	}
	return patterns[0].second;
}

// -- instances ----------------------------------------------------------------------

std::size_t Chosen::used() const {
	std::size_t count = 0;
	for (const auto& x : instances) {
		count += x.size();
	}
	return count;
}

InstanceLists candidates(const Args& args, const Inputs& inputs, const Graph& pattern) {
	if (const auto file = args.get("instances")) {
		if (inputs.data.size() > 1) {
			return io::read_collection_instances(*file, inputs.data, pattern);
		}
		return {io::read_instances(*file, inputs.data[0], pattern)};
	}
	try {
		return compression::find_in_collection(inputs.data, pattern,
		                                       std::stoull(*args.get("max_instances")));
	} catch (const CompressionError& exc) {
		const std::string text = exc.what();
		if (text.find("more than") == std::string::npos) {
			throw;
		}
		throw CompressionError(text + "; raise --max-instances");
	}
}

namespace {

// The graphs that have an instance.
std::vector<int> having(const InstanceLists& found) {
	std::vector<int> out;
	for (std::size_t i = 0; i < found.size(); ++i) {
		if (!found[i].empty()) {
			out.push_back(static_cast<int>(i));
		}
	}
	return out;
}

} // namespace

Chosen choose(const Args& args, const Inputs& inputs, const Graph& pattern,
              const InstanceLists& found, Mode mode, const codes::CodeConfig& config,
              bool theoretical) {
	compression::SelectOptions options;
	options.mode = mode;
	options.graph_type = inputs.type;
	options.config = config;
	std::size_t total = 0;
	for (const auto& x : found) {
		total += count_distinct(x);
	}
	if (args.flag("no_select")) {
		// Checks that they are disjoint.
		collection_length(inputs.data, pattern, found, std::nullopt, options);
		return {found, found.size() == 1 ? std::vector<int>{0} : having(found), total,
		        "all"};
	}
	options.check = false;
	options.theoretical = theoretical;
	options.method = compression::method_from_name(*args.get("method"));
	options.objective = compression::objective_from_name(*args.get("objective"));
	if (const auto limit = args.get("limit")) {
		options.limit = std::stoull(*limit);
	}
	compression::CollectionSelection s =
	    select_in_collection(inputs.data, pattern, found, options);
	return {std::move(s.instances), std::move(s.compressed), total,
	        s.optimal ? "best set" : method_name(s.method)};
}

std::size_t support(const InstanceLists& found) {
	return having(found).size();
}

void write_found(const InstanceLists& found, std::ostream& out) {
	if (found.size() == 1) {
		io::write_instances(found[0], out);
	} else {
		io::write_collection_instances(found, out);
	}
}

void save_instances(const Args& args, Streams& s, const InstanceLists& instances) {
	if (const auto path = args.get("save_instances")) {
		if (*path == stdio) {
			write_found(instances, s.out);
		} else if (instances.size() == 1) {
			io::write_instances(instances[0], *path);
		} else {
			io::write_collection_instances(instances, *path);
		}
	}
}

} // namespace itgm::cli

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <istream>
#include <map>
#include <ostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/formats.hpp"
#include "itgm/io/label_maps.hpp"
#include "itgm/io/native.hpp"
#include "itgm/version.hpp"

#include "cli/args.hpp"
#include "cli/cli.hpp"

namespace itgm::cli {

namespace fs = std::filesystem;
using codes::CodeConfig;
using codes::GraphCode;
using detail::py_repr;

namespace {

const std::string stdio = "-";

struct Streams {
	std::istream& in;
	std::ostream& out;
	std::ostream& err;
};

Option opt(std::vector<std::string> names, std::string dest, bool flag = false) {
	Option o;
	o.names = std::move(names);
	o.dest = std::move(dest);
	o.flag = flag;
	return o;
}

// -- formats ------------------------------------------------------------------------

struct Format {
	std::string name;
	std::vector<std::string> extensions;
	bool writable = true;
	bool folder = false;
	bool networkx = false;
};

const std::vector<Format>& formats() {
	static const std::vector<Format> all = {
	    {"itgm", {".itgm"}},
	    {"subdue", {".g"}},
	    {"gspan", {".gspan"}},
	    {"edgelist", {".edges", ".tsv", ".csv"}},
	    {"tu", {}, false, true},
	    {"graphml", {".graphml"}, true, false, true},
	    {"gml", {".gml"}, true, false, true},
	};
	return all;
}

std::vector<std::string> format_names(bool writable_only) {
	std::vector<std::string> out;
	for (const auto& f : formats()) {
		if (!writable_only || f.writable) {
			out.push_back(f.name);
		}
	}
	return out;
}

const Format& format_named(const std::string& name) {
	for (const auto& f : formats()) {
		if (f.name == name) {
			return f;
		}
	}
	throw GraphError("unknown format " + py_repr(name));
}

std::string suffix(const std::string& path) {
	std::string ext = fs::path(path).extension().string();
	if (ext == ".") {
		ext.clear();
	}
	std::transform(ext.begin(), ext.end(), ext.begin(),
	               [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
	return ext;
}

std::string with_suffix(const std::string& path, const std::string& ext) {
	fs::path p(path);
	p.replace_extension(ext);
	return p.string();
}

Format detect(const std::string& path, const std::optional<std::string>& given,
              bool writing) {
	const Format* fmt = nullptr;
	if (given) {
		fmt = &format_named(*given);
	} else if (path == stdio) {
		fmt = &format_named("itgm");
	} else if (!writing && fs::is_directory(path)) {
		fmt = &format_named("tu");
	} else {
		const std::string ext = suffix(path);
		for (const auto& f : formats()) {
			if (std::find(f.extensions.begin(), f.extensions.end(), ext) !=
			    f.extensions.end()) {
				fmt = &f;
				break;
			}
		}
		if (!fmt) {
			throw GraphError(
			    "cannot tell the format of " + py_repr(path) +
			    " from its extension; use " + (writing ? "--to" : "--from") +
			    " with one of: " + detail::join(format_names(false), ", "));
		}
	}
	if (writing && !fmt->writable) {
		throw GraphError("the " + fmt->name + " format can only be read");
	}
	if (fmt->folder && path == stdio) {
		throw GraphError("the " + fmt->name + " format reads a folder, not stdin");
	}
	return *fmt;
}

[[noreturn]] void no_networkx() {
	throw GraphError("GraphML and GML need networkx, so only the Python tools read and "
	                 "write them: pip install \"itgm[networkx] @ "
	                 "git+https://github.com/jagraves21/ITGM.git\"");
}

void add_input_options(Parser& p) {
	p.add(Positional{"input", "INPUT", "graph file, TU dataset folder, or - for stdin",
	                 false});
	Option from = opt({"--from"}, "from_format");
	from.choices = format_names(false);
	from.help = "input format (default: from the extension; itgm for stdin)";
	from.group = "input";
	p.add(from);
	Option labels = opt({"--labels"}, "labels");
	labels.metavar = "FILE";
	labels.help = "label names for an itgm input (default: the .labels file beside it)";
	labels.group = "input";
	p.add(labels);
	Option directed = opt({"--edgelist-directed"}, "edgelist_directed", true);
	directed.help = "read an edge list's edges as directed";
	directed.group = "input";
	p.add(directed);
	Option negative = opt({"--negative"}, "negative", true);
	negative.help =
	    "read a SUBDUE file's negative examples instead of the positive ones";
	negative.group = "input";
	p.add(negative);
	for (const char* which : {"vertex", "edge"}) {
		Option o =
		    opt({std::string("--") + which + "-label"}, std::string(which) + "_label");
		o.metavar = "KEY";
		o.default_value = "label";
		o.help = std::string("GraphML or GML ") + which +
		         " attribute holding labels (Python tools only)";
		o.group = "input";
		p.add(o);
	}
}

std::optional<std::string> label_file(const std::string& path,
                                      const std::optional<std::string>& given) {
	if (given) {
		return given;
	}
	if (path == stdio) {
		return std::nullopt;
	}
	const std::string sibling = with_suffix(path, ".labels");
	if (fs::is_regular_file(sibling)) {
		return sibling;
	}
	return std::nullopt;
}

Dataset read_input(const Args& args, Streams& s) {
	const std::string path = *args.get("input");
	const Format fmt = detect(path, args.get("from_format"), false);
	const bool from_stdin = path == stdio;
	const std::string name = from_stdin ? "<stdin>" : path;
	const auto labels = args.get("labels");
	if (fmt.name == "itgm") {
		const auto lf = label_file(path, labels);
		return from_stdin ? io::read_dataset(s.in, name, lf)
		                  : io::read_dataset(path, lf);
	}
	if (labels) {
		throw GraphError("--labels applies only to an itgm input");
	}
	if (fmt.name == "subdue") {
		return from_stdin ? io::read_subdue(s.in, name, true, args.flag("negative"))
		                  : io::read_subdue(path, true, args.flag("negative"));
	}
	if (fmt.name == "gspan") {
		return from_stdin ? io::read_gspan(s.in, name) : io::read_gspan(path);
	}
	if (fmt.name == "edgelist") {
		const bool d = args.flag("edgelist_directed");
		return from_stdin ? io::read_edgelist(s.in, name, d)
		                  : io::read_edgelist(path, d);
	}
	if (fmt.name == "tu") {
		return io::read_tudataset(path);
	}
	no_networkx();
}

std::vector<std::string> write_output(const Dataset& data, const std::string& path,
                                      const Format& fmt,
                                      std::optional<std::string> labels, Streams& s) {
	const bool to_stdout = path == stdio;
	std::vector<std::string> written;
	if (!to_stdout) {
		written.push_back(path);
	}
	if (fmt.name == "itgm") {
		if (!labels && !to_stdout && data.label_maps().any()) {
			labels = with_suffix(path, ".labels");
		}
		if (to_stdout) {
			io::write_dataset(data, s.out, labels);
		} else {
			io::write_dataset(data, path, labels);
		}
		if (labels) {
			written.push_back(*labels);
		}
		return written;
	}
	if (labels) {
		throw GraphError("--out-labels applies only to an itgm output");
	}
	if (fmt.name == "subdue") {
		to_stdout ? io::write_subdue(data, s.out) : io::write_subdue(data, path);
	} else if (fmt.name == "gspan") {
		to_stdout ? io::write_gspan(data, s.out) : io::write_gspan(data, path);
	} else if (fmt.name == "edgelist") {
		to_stdout ? io::write_edgelist(data, s.out) : io::write_edgelist(data, path);
	} else {
		no_networkx();
	}
	return written;
}

// -- graph type, alphabets and code settings ------------------------------------------

const std::map<std::string, Labeling> labelings = {{"single", Labeling::single},
                                                   {"multi", Labeling::multi}};

const char* label_flag(Part p) {
	switch (p) {
	case Part::vertex:
		return "--vertex-labels";
	case Part::undirected:
		return "--undirected-labels";
	case Part::directed:
		return "--directed-labels";
	}
	return "";
}

std::string label_dest(Part p) {
	return std::string(part_name(p)) + "_labels";
}

void add_type_options(Parser& p, const std::string& base) {
	const std::string g = "graph type";
	p.describe_group(g, "Each flag turns on one feature of the type, starting from " +
	                        base + ".");
	auto flag = [&](const std::string& name, const std::string& help) {
		Option o = opt({"--" + name}, name, true);
		o.help = help;
		o.group = g;
		p.add(o);
	};
	flag("directed", "allow directed edges (with undirected edges present: mixed)");
	flag("mixed", "allow undirected and directed edges");
	flag("hyper", "allow hyperedges");
	flag("multi", "allow parallel edges");
	flag("loops", "allow self-loops");
	for (Part part : parts) {
		Option o = opt({label_flag(part)}, label_dest(part));
		o.choices = {"single", "multi"};
		o.metavar = "{single,multi}";
		const std::string what = part == Part::vertex
		                             ? std::string("vertices")
		                             : std::string(part_name(part)) + " edges";
		o.help =
		    "label " + what + " with one label (single) or a set of labels (multi)";
		o.group = g;
		p.add(o);
	}
	flag("general", "the general type: every feature on, every part multi-labeled");
}

GraphType type_from_args(const Args& args, GraphType base, bool undirected_edges) {
	if (args.flag("general")) {
		return GraphType::general();
	}
	Directedness d = base.directedness;
	if (args.flag("mixed")) {
		d = Directedness::mixed;
	} else if (args.flag("directed") && d == Directedness::undirected) {
		d = undirected_edges ? Directedness::mixed : Directedness::directed;
	}
	GraphType flags;
	flags.directedness = d;
	flags.hyper = args.flag("hyper");
	flags.multi = args.flag("multi");
	flags.loops = args.flag("loops");
	for (Part part : parts) {
		const auto v = args.get(label_dest(part));
		flags.set_labeling(part, v ? labelings.at(*v) : Labeling::none);
	}
	base.directedness = d;
	return base | flags;
}

std::vector<std::string> type_flags(const GraphType& t) {
	std::vector<std::string> flags;
	if (t.directedness != Directedness::undirected) {
		flags.push_back(std::string("--") + directedness_name(t.directedness));
	}
	if (t.hyper) {
		flags.emplace_back("--hyper");
	}
	if (t.multi) {
		flags.emplace_back("--multi");
	}
	if (t.loops) {
		flags.emplace_back("--loops");
	}
	for (Part part : parts) {
		const Labeling l = t.labeling(part);
		if (l != Labeling::none) {
			flags.emplace_back(label_flag(part));
			flags.emplace_back(l == Labeling::single ? "single" : "multi");
		}
	}
	return flags;
}

std::string check_alphabets(const std::string& text) {
	std::vector<std::string> pieces;
	std::size_t start = 0;
	while (true) {
		const auto comma = text.find(',', start);
		pieces.push_back(text.substr(start, comma - start));
		if (comma == std::string::npos) {
			break;
		}
		start = comma + 1;
	}
	bool ok = pieces.size() == 3;
	for (const auto& piece : pieces) {
		ok = ok && detail::is_digits(detail::strip(piece));
	}
	if (!ok) {
		throw UsageError("expected three sizes V,U,D such as 2,0,0, got " +
		                 py_repr(text));
	}
	for (const auto& piece : pieces) {
		if (std::string(detail::strip(piece)).size() > 9) {
			throw UsageError("alphabet size " + std::string(detail::strip(piece)) +
			                 " is too large");
		}
	}
	return text;
}

Alphabets parse_alphabets(const std::string& text) {
	std::vector<int> sizes;
	std::size_t start = 0;
	for (int i = 0; i < 3; ++i) {
		const auto comma = text.find(',', start);
		sizes.push_back(
		    std::stoi(std::string(detail::strip(text.substr(start, comma - start)))));
		start = comma + 1;
	}
	return Alphabets(sizes[0], sizes[1], sizes[2]);
}

void add_alphabet_option(Parser& p, bool required) {
	Option o = opt({"--alphabets"}, "alphabets");
	o.metavar = "V,U,D";
	o.required = required;
	o.help = "sizes of the vertex, undirected edge and directed edge alphabets" +
	         std::string(required ? "" : " (default: the input's alphabets)");
	o.check = check_alphabets;
	p.add(o);
}

Alphabets code_alphabets(const Dataset& data, const GraphType& t) {
	std::array<int, 3> sizes{};
	for (Part part : parts) {
		int size = data.alphabets().size(part);
		if (t.labeling(part) != Labeling::none) {
			size = std::max(size, 1);
		}
		sizes[static_cast<int>(part)] = size;
	}
	return Alphabets(sizes[0], sizes[1], sizes[2]);
}

void add_code_options(Parser& p, bool canonical) {
	const std::string g = "code settings";
	Option ic = opt({"--integer-code"}, "integer_code");
	for (auto c : codes::integer_codes) {
		ic.choices.emplace_back(codes::integer_code_name(c));
	}
	ic.default_value = "delta";
	ic.help = "the code for every integer in the codeword (default: %(default)s)";
	ic.group = g;
	p.add(ic);
	Option cc = opt({"--count-code"}, "count_code");
	for (auto c : codes::count_codes) {
		cc.choices.emplace_back(codes::count_code_name(c));
	}
	cc.default_value = "k-n+1";
	cc.help = "the integer each matrix code sends for its number of ones, k, with n "
	          "columns (default: %(default)s)";
	cc.group = g;
	p.add(cc);
	if (canonical) {
		Option cf = opt({"--canonical"}, "canonical");
		cf.choices = {"refined", "lexmin"};
		cf.default_value = "refined";
		cf.help = "the vertex and edge order of the codeword (default: %(default)s)";
		cf.group = g;
		p.add(cf);
	}
}

CodeConfig config_from_args(const Args& args) {
	CodeConfig c;
	c.integer_code = codes::integer_code_from_name(*args.get("integer_code"));
	c.count_code = codes::count_code_from_name(*args.get("count_code"));
	c.canonical_form =
	    codes::canonical_form_from_name(args.get("canonical").value_or("refined"));
	return c;
}

std::string check_int(const std::string& text) {
	std::string t(detail::strip(text));
	std::string digits = t;
	if (!t.empty() && (t[0] == '-' || t[0] == '+')) {
		digits = t.substr(1);
	}
	if (!detail::is_digits(digits) || digits.size() > 18) {
		throw UsageError("invalid int value: " + py_repr(text));
	}
	return t;
}

void add_graph_option(Parser& p) {
	Option o = opt({"--graph"}, "graph");
	o.metavar = "I";
	o.help = "use only graph I of a file with several graphs, counting from 0";
	o.check = check_int;
	p.add(o);
}

std::vector<std::pair<std::size_t, Graph>>
select_graphs(const Dataset& data, const std::optional<std::string>& index) {
	std::vector<std::pair<std::size_t, Graph>> out;
	if (!index) {
		for (std::size_t i = 0; i < data.size(); ++i) {
			out.emplace_back(i, data[i]);
		}
		return out;
	}
	const long long i = std::stoll(*index);
	if (i < 0 || static_cast<std::size_t>(i) >= data.size()) {
		throw GraphError(
		    "--graph " + std::to_string(i) + " is out of range: the input has " +
		    std::to_string(data.size()) + " graph" + (data.size() != 1 ? "s" : ""));
	}
	out.emplace_back(static_cast<std::size_t>(i), data[static_cast<std::size_t>(i)]);
	return out;
}

std::pair<GraphCode, std::vector<std::pair<std::size_t, Graph>>>
input_code(const Args& args, const Dataset& data) {
	bool undirected = false;
	for (const Graph& g : data) {
		undirected = undirected || !g.undirected_edges().empty();
	}
	const GraphType t = type_from_args(args, data.minimal_type(), undirected);
	const auto given = args.get("alphabets");
	const Alphabets alphabets =
	    given ? parse_alphabets(*given) : code_alphabets(data, t);
	GraphCode code(t, alphabets, config_from_args(args));
	auto graphs = select_graphs(data, args.get("graph"));
	for (auto& [i, g] : graphs) {
		g = g.as_type(t);
	}
	return {code, graphs};
}

std::string pad(const std::string& s, std::size_t width) {
	return s.size() >= width ? s : s + std::string(width - s.size(), ' ');
}

std::string rstrip(std::string s) {
	while (!s.empty() && detail::is_space(s.back())) {
		s.pop_back();
	}
	return s;
}

// -- commands -------------------------------------------------------------------------

struct Command {
	std::string name;
	std::string description;
	void (*configure)(Parser&);
	int (*run)(const Args&, Streams&);
};

void configure_convert(Parser& p) {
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

int run_convert(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	const std::string output = *args.get("output");
	const Format fmt = detect(output, args.get("to_format"), true);
	write_output(data, output, fmt, args.get("out_labels"), s);
	return 0;
}

void configure_info(Parser& p) {
	add_input_options(p);
}

int run_info(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	std::size_t directed = 0;
	std::size_t total = 0;
	std::size_t vertices = 0;
	for (const Graph& g : data) {
		directed += g.directed_edges().size();
		total += g.num_edges();
		vertices += static_cast<std::size_t>(g.num_vertices());
	}
	const Alphabets& a = data.alphabets();
	const auto flags = type_flags(data.minimal_type());
	const std::vector<std::pair<std::string, std::string>> rows = {
	    {"graphs", std::to_string(data.size())},
	    {"vertices", std::to_string(vertices)},
	    {"edges", std::to_string(total - directed) + " undirected, " +
		              std::to_string(directed) + " directed"},
	    {"alphabets", std::to_string(a.vertex()) + "," +
		                  std::to_string(a.undirected()) + "," +
		                  std::to_string(a.directed())},
	    {"type", flags.empty() ? "simple (no flags)" : detail::join(flags, " ")},
	};
	for (const auto& [key, value] : rows) {
		s.out << pad(key, 10) << " " << value << "\n";
	}
	return 0;
}

void configure_encode(Parser& p) {
	add_input_options(p);
	add_graph_option(p);
	Option parts = opt({"--parts"}, "parts", true);
	parts.help = "print each part of the codeword on its own line, with its name";
	p.add(parts);
	add_type_options(p, "the input's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, true);
}

int run_encode(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	auto [code, graphs] = input_code(args, data);
	for (std::size_t n = 0; n < graphs.size(); ++n) {
		const auto& [i, g] = graphs[n];
		if (!args.flag("parts")) {
			s.out << code.encode(g).str() << "\n";
			continue;
		}
		if (graphs.size() > 1) {
			s.out << (n ? "\n" : "") << "graph " << i << "\n";
		}
		const auto parts = code.parts(g);
		std::size_t width = 0;
		for (const auto& [name, bits] : parts) {
			width = std::max(width, name.size());
		}
		for (const auto& [name, bits] : parts) {
			s.out << rstrip(pad(name, width) + "  " + bits.str()) << "\n";
		}
	}
	return 0;
}

std::string check_precision(const std::string& text) {
	if (!detail::is_digits(text) || text.size() > 3) {
		throw UsageError("expected an integer >= 0, got " + py_repr(text));
	}
	return text;
}

void configure_length(Parser& p) {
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
	Option precision = opt({"--precision"}, "precision");
	precision.metavar = "N";
	precision.default_value = "3";
	precision.help = "decimal places of the theoretical length (default: %(default)s)";
	precision.group = "output";
	precision.check = check_precision;
	p.add(precision);
	add_type_options(p, "the input's minimal type");
	add_alphabet_option(p, false);
	add_code_options(p, false);
}

std::vector<std::string> table(const std::vector<std::vector<std::string>>& rows) {
	std::vector<std::size_t> widths(rows[0].size(), 0);
	for (const auto& r : rows) {
		for (std::size_t c = 0; c < r.size(); ++c) {
			widths[c] = std::max(widths[c], r[c].size());
		}
	}
	std::vector<std::string> out;
	for (const auto& r : rows) {
		std::string line;
		for (std::size_t c = 0; c < r.size(); ++c) {
			line += (c ? "  " : "") + pad(r[c], widths[c]);
		}
		out.push_back(rstrip(line));
	}
	return out;
}

int run_length(const Args& args, Streams& s) {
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

void configure_decode(Parser& p) {
	p.add(Positional{"codewords", "CODEWORD", "codewords to decode", true});
	const std::string g = "input and output";
	Option input = opt({"--input"}, "input");
	input.metavar = "FILE";
	input.help = "read codewords from FILE, one per line (- for stdin)";
	input.group = g;
	p.add(input);
	Option output = opt({"-o", "--output"}, "output");
	output.metavar = "FILE";
	output.default_value = stdio;
	output.help = "save the graphs to FILE (default: print them as .itgm)";
	output.group = g;
	p.add(output);
	Option to = opt({"--to"}, "to_format");
	to.choices = format_names(true);
	to.help = "output format (default: from the extension; itgm for stdout)";
	to.group = g;
	p.add(to);
	Option labels = opt({"--labels"}, "labels");
	labels.metavar = "FILE";
	labels.help = "a .labels file whose names the decoded graphs get";
	labels.group = g;
	p.add(labels);
	Option out_labels = opt({"--out-labels"}, "out_labels");
	out_labels.metavar = "FILE";
	out_labels.help = "where an itgm output's label names go (default: the .labels "
	                  "file beside it, when there are names)";
	out_labels.group = g;
	p.add(out_labels);
	add_type_options(p, "a simple graph");
	add_alphabet_option(p, true);
	add_code_options(p, false);
}

std::vector<std::string> split_lines(const std::string& text) {
	std::vector<std::string> lines;
	std::size_t start = 0;
	while (start < text.size()) {
		auto nl = text.find('\n', start);
		std::string line =
		    text.substr(start, nl == std::string::npos ? nl : nl - start);
		if (!line.empty() && line.back() == '\r') {
			line.pop_back();
		}
		lines.push_back(line);
		if (nl == std::string::npos) {
			break;
		}
		start = nl + 1;
	}
	return lines;
}

std::string read_all(std::istream& in) {
	return std::string(std::istreambuf_iterator<char>(in), {});
}

std::vector<std::string> read_codewords(const Args& args, Streams& s) {
	const auto& given = args.list("codewords");
	const auto input = args.get("input");
	if (!given.empty() && input) {
		throw CodeError("give codewords as arguments or with --input, not both");
	}
	std::vector<std::string> lines;
	if (!given.empty()) {
		lines = given;
	} else if (!input || *input == stdio) {
		lines = split_lines(read_all(s.in));
	} else {
		std::ifstream f(*input, std::ios::binary);
		if (!f) {
			throw FileError(*input, "No such file or directory");
		}
		lines = split_lines(read_all(f));
	}
	std::vector<std::string> words;
	for (const auto& line : lines) {
		std::string word;
		for (char c : line) {
			if (!detail::is_space(c)) {
				word += c;
			}
		}
		if (word.empty() || word[0] == '#') {
			continue;
		}
		if (word.find_first_not_of("01") != std::string::npos) {
			throw CodeError("a codeword may hold only 0s and 1s, got " +
			                py_repr(detail::strip(line)));
		}
		words.push_back(word);
	}
	if (words.empty()) {
		throw CodeError("no codewords to decode");
	}
	return words;
}

int run_decode(const Args& args, Streams& s) {
	const GraphType t = type_from_args(args, GraphType::simple(), false);
	const GraphCode code(t, parse_alphabets(*args.get("alphabets")),
	                     config_from_args(args));
	const std::string output = *args.get("output");
	const Format fmt = detect(output, args.get("to_format"), true);
	const auto words = read_codewords(args, s);
	std::vector<Graph> graphs;
	for (std::size_t n = 0; n < words.size(); ++n) {
		try {
			graphs.push_back(code.decode(words[n]));
		} catch (const DecodeError& exc) {
			const std::string where =
			    words.size() > 1 ? "codeword " + std::to_string(n) + ": " : "";
			throw DecodeError(where + exc.what());
		}
	}
	const auto labels = args.get("labels");
	LabelMaps maps = labels ? io::read_label_maps(*labels) : LabelMaps();
	const Dataset data =
	    graphs.size() == 1 ? Dataset(graphs.front(), maps) : Dataset(graphs, maps);
	write_output(data, output, fmt, args.get("out_labels"), s);
	return 0;
}

const std::vector<Command>& commands() {
	static const std::vector<Command> all = {
	    {"convert",
		 "Convert a graph file to another format.\n\n"
		 "Formats come from the file extensions, or from --from and --to:\n"
		 "itgm (.itgm), subdue (.g), gspan (.gspan), edgelist (.edges, .tsv, .csv),\n"
		 "and tu (a TU Dortmund dataset folder, read only). GraphML (.graphml) and\n"
		 "GML (.gml) need networkx and are only in the Python tools. A .itgm file's\n"
		 "label names are read from and written to the .labels file beside it.\n",
		 configure_convert, run_convert},
	    {"info",
		 "Print a graph file's size, alphabets and minimal type.\n\n"
		 "The type line gives the flags that select the minimal type in encode, "
		 "length\n"
		 "and decode; the alphabets line gives the value for --alphabets.\n",
		 configure_info, run_info},
	    {"encode",
		 "Print the codeword of each graph in a file, one line per graph.\n\n"
		 "The code is the input's minimal type and alphabets, unless the graph type\n"
		 "flags or --alphabets ask for more; all graphs of a file use the same code. "
		 "A\n"
		 "codeword is a string of 0s and 1s. With --parts, each graph's codeword is\n"
		 "printed as its named parts instead, one per line.\n",
		 configure_encode, run_encode},
	    {"length",
		 "Print the exact and theoretical codeword lengths of each graph in a file.\n\n"
		 "Lengths depend only on counts, so they need no canonical form and are fast "
		 "on\n"
		 "large graphs. The exact length is the codeword's number of bits; the\n"
		 "theoretical length replaces each ceil(lg x) of a fixed-length or subset "
		 "code\n"
		 "with lg x. The code is chosen as in encode.\n",
		 configure_length, run_length},
	    {"decode",
		 "Decode codewords back to graphs, and print or save them.\n\n"
		 "Codewords are strings of 0s and 1s; spaces in them are ignored. They come\n"
		 "from the arguments, from --input, or one per line on stdin (blank lines and\n"
		 "lines starting with # are skipped). The receiver must know the code, so the\n"
		 "graph type flags (starting from a simple graph) and --alphabets must match "
		 "the\n"
		 "ones used to encode; itgm info prints them for a graph file. Decoded graphs\n"
		 "are in canonical order and are printed as .itgm, or saved with --output.\n",
		 configure_decode, run_decode},
	};
	return all;
}

const Command& command_named(const std::string& name) {
	for (const auto& c : commands()) {
		if (c.name == name) {
			return c;
		}
	}
	throw GraphError("unknown command " + name);
}

int execute(const Command& c, const std::string& prog,
            const std::vector<std::string>& args, Streams& s) {
	Parser parser(prog, c.description);
	c.configure(parser);
	Args parsed;
	try {
		parsed = parser.parse(args, s.out);
	} catch (const EarlyExit&) {
		return 0;
	} catch (const UsageError& exc) {
		s.err << parser.usage() << prog << ": error: " << exc.what() << "\n";
		return 2;
	}
	try {
		return c.run(parsed, s);
	} catch (const FileError& exc) {
		s.err << prog << ": error: " << exc.filename() << ": " << exc.what() << "\n";
	} catch (const std::exception& exc) {
		s.err << prog << ": error: " << exc.what() << "\n";
	}
	return 1;
}

} // namespace

const std::vector<std::string>& command_names() {
	static const std::vector<std::string> names = [] {
		std::vector<std::string> out;
		for (const auto& c : commands()) {
			out.push_back(c.name);
		}
		return out;
	}();
	return names;
}

int main(const std::vector<std::string>& args, std::istream& in, std::ostream& out,
         std::ostream& err) {
	Streams s{in, out, err};
	const std::string usage = "usage: itgm [-h] [--version] COMMAND ...\n";
	auto fail = [&](const std::string& message) {
		err << usage << "itgm: error: " << message << "\n";
		return 2;
	};
	if (args.empty()) {
		return fail("the following arguments are required: COMMAND");
	}
	const std::string& first = args[0];
	if (first == "-h" || first == "--help") {
		out << usage
		    << "\nInformation-Theoretic Graph Mining: graph codes and tools.\n\n"
		       "positional arguments:\n  COMMAND\n";
		for (const auto& c : commands()) {
			const std::string summary =
			    c.description.substr(0, c.description.find('\n'));
			out << "    " << pad(c.name, 20) << summary << "\n";
		}
		out << "\noptions:\n  -h, --help            show this help message and exit\n"
		       "  --version             show program's version number and exit\n";
		return 0;
	}
	if (first == "--version") {
		out << "itgm " << itgm::version() << "\n";
		return 0;
	}
	const auto& names = command_names();
	if (std::find(names.begin(), names.end(), first) == names.end()) {
		if (first.size() > 1 && first[0] == '-') {
			return fail("the following arguments are required: COMMAND");
		}
		std::vector<std::string> quoted;
		for (const auto& n : names) {
			quoted.push_back(py_repr(n));
		}
		return fail("argument COMMAND: invalid choice: " + py_repr(first) +
		            " (choose from " + detail::join(quoted, ", ") + ")");
	}
	const std::vector<std::string> rest(args.begin() + 1, args.end());
	return execute(command_named(first), "itgm " + first, rest, s);
}

int command_main(const std::string& name, const std::vector<std::string>& args,
                 std::istream& in, std::ostream& out, std::ostream& err) {
	Streams s{in, out, err};
	return execute(command_named(name), "itgm-" + name, args, s);
}

} // namespace itgm::cli

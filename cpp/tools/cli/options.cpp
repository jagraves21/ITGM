#include "cli/options.hpp"

#include <algorithm>
#include <array>
#include <map>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

#include "cli/command.hpp"

namespace itgm::cli {

using codes::CodeConfig;
using codes::GraphCode;
using detail::py_repr;

namespace {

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

std::string check_precision(const std::string& text) {
	if (!detail::is_digits(text) || text.size() > 3) {
		throw UsageError("expected an integer >= 0, got " + py_repr(text));
	}
	return text;
}

} // namespace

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

std::string check_count(const std::string& text) {
	if (!detail::is_digits(text)) {
		throw UsageError("expected an integer >= 0, got " + py_repr(text));
	}
	const std::string largest = "18446744073709551615";
	const std::string digits =
	    text.substr(std::min(text.find_first_not_of('0'), text.size() - 1));
	const bool too_large = digits.size() > largest.size() ||
	                       (digits.size() == largest.size() && digits > largest);
	return too_large ? largest : digits;
}

void add_graph_option(Parser& p) {
	Option o = opt({"--graph"}, "graph");
	o.metavar = "I";
	o.help = "use only graph I of a file with several graphs, counting from 0";
	o.check = check_int;
	p.add(o);
}

IndexedGraphs select_graphs(const Dataset& data,
                            const std::optional<std::string>& index,
                            const std::string& option) {
	IndexedGraphs out;
	if (!index) {
		for (std::size_t i = 0; i < data.size(); ++i) {
			out.emplace_back(i, data[i]);
		}
		return out;
	}
	const long long i = std::stoll(*index);
	if (i < 0 || static_cast<std::size_t>(i) >= data.size()) {
		throw GraphError(
		    option + " " + std::to_string(i) + " is out of range: the input has " +
		    std::to_string(data.size()) + " graph" + (data.size() != 1 ? "s" : ""));
	}
	out.emplace_back(static_cast<std::size_t>(i), data[static_cast<std::size_t>(i)]);
	return out;
}

std::pair<GraphCode, IndexedGraphs> input_code(const Args& args, const Dataset& data) {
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

void add_precision_option(Parser& p, const std::string& group) {
	Option precision = opt({"--precision"}, "precision");
	precision.metavar = "N";
	precision.default_value = "3";
	precision.help = "decimal places of the theoretical length (default: %(default)s)";
	precision.group = group;
	precision.check = check_precision;
	p.add(precision);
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

} // namespace itgm::cli

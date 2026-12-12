#include <fstream>
#include <map>
#include <optional>
#include <tuple>

#include "itgm/detail/io_text.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/io/formats.hpp"

namespace itgm::io {

using detail::Location;
using detail::parse_int;

namespace {

std::vector<std::pair<int, std::vector<std::string>>>
lines_of(const std::string& path) {
	auto f = detail::open_in(path);
	std::vector<std::pair<int, std::vector<std::string>>> out;
	std::string raw;
	for (int number = 1; detail::read_line(*f, raw); ++number) {
		auto tokens = detail::split_ws(detail::replace_all(raw, ",", " "));
		if (!tokens.empty()) {
			out.emplace_back(number, std::move(tokens));
		}
	}
	return out;
}

std::vector<std::string> column(const std::string& path) {
	Location loc(path);
	std::vector<std::string> values;
	for (auto& [number, tokens] : lines_of(path)) {
		if (tokens.size() != 1) {
			throw loc.error("expected one value per line", number);
		}
		values.push_back(tokens[0]);
	}
	return values;
}

#if defined(_WIN32)
constexpr char sep = '\\';
#else
constexpr char sep = '/';
#endif

bool is_sep(char c) {
#if defined(_WIN32)
	return c == '/' || c == '\\';
#else
	return c == '/';
#endif
}

// The folder as Python's pathlib prints it: no empty or "." parts, and the
// platform's separator. (std::filesystem would need macOS 10.15.)
std::string normalize(const std::string& folder) {
	std::string root;
	std::size_t i = 0;
	if (!folder.empty() && is_sep(folder[0])) {
		root = std::string(1, sep);
		while (i < folder.size() && is_sep(folder[i])) {
			++i;
		}
	}
	std::vector<std::string> parts;
	while (i < folder.size()) {
		std::size_t j = i;
		while (j < folder.size() && !is_sep(folder[j])) {
			++j;
		}
		const std::string part = folder.substr(i, j - i);
		if (!part.empty() && part != ".") {
			parts.push_back(part);
		}
		i = j + 1;
	}
	std::string out = root;
	for (std::size_t k = 0; k < parts.size(); ++k) {
		if (k) {
			out += sep;
		}
		out += parts[k];
	}
	return out.empty() ? "." : out;
}

bool file_exists(const std::string& path) {
	return std::ifstream(path).good();
}

} // namespace

Dataset read_tudataset(const std::string& folder, const std::string& name_) {
	const std::string dir = normalize(folder);
	std::string name = name_;
	if (name.empty()) {
		const std::size_t last = dir.find_last_of(sep);
		name = last == std::string::npos ? dir : dir.substr(last + 1);
		if (name == ".") {
			name.clear();
		}
	}
	auto path = [&](const std::string& key) {
		const std::string file = name + "_" + key + ".txt";
		return dir == "." ? file : (dir.back() == sep ? dir : dir + sep) + file;
	};
	detail::Assembler asm_;

	Location indicator_loc(path("graph_indicator"));
	std::vector<int> graph_of;
	{
		const auto values = column(path("graph_indicator"));
		for (std::size_t i = 0; i < values.size(); ++i) {
			indicator_loc.line = static_cast<int>(i + 1);
			graph_of.push_back(parse_int(values[i], indicator_loc, "the graph id") - 1);
		}
	}
	const std::size_t num_nodes = graph_of.size();
	if (!num_nodes) {
		throw indicator_loc.error("the dataset has no nodes", 0);
	}
	std::vector<int> local;
	std::vector<int> sizes;
	for (std::size_t node = 0; node < num_nodes; ++node) {
		const int gid = graph_of[node];
		if (gid != static_cast<int>(sizes.size()) - 1) {
			if (gid != static_cast<int>(sizes.size())) {
				throw indicator_loc.error(
				    "graph ids must start at 1 and increase by 1, got " +
				        std::to_string(gid + 1),
				    static_cast<int>(node + 1));
			}
			sizes.push_back(0);
		}
		local.push_back(sizes[static_cast<std::size_t>(gid)]);
		sizes[static_cast<std::size_t>(gid)] += 1;
	}

	std::vector<std::vector<IntSet>> vlabels;
	for (int n : sizes) {
		vlabels.emplace_back(static_cast<std::size_t>(n));
	}
	if (file_exists(path("node_labels"))) {
		const auto values = column(path("node_labels"));
		if (values.size() != num_nodes) {
			throw Location(path("node_labels"))
			    .error(std::to_string(values.size()) + " labels for " +
				           std::to_string(num_nodes) + " nodes",
				       0);
		}
		for (std::size_t node = 0; node < num_nodes; ++node) {
			const int label = asm_.label(Part::vertex, values[node]);
			vlabels[static_cast<std::size_t>(graph_of[node])]
			       [static_cast<std::size_t>(local[node])] = {label};
		}
	}

	Location a_loc(path("A"));
	struct Pair {
		int line;
		int r;
		int c;
	};
	std::vector<Pair> pairs;
	for (auto& [number, tokens] : lines_of(path("A"))) {
		if (tokens.size() != 2) {
			throw a_loc.error("expected 'row, col'", number);
		}
		const int r = parse_int(tokens[0], a_loc, "a node id");
		const int c = parse_int(tokens[1], a_loc, "a node id");
		for (int v : {r, c}) {
			if (v < 1 || static_cast<std::size_t>(v) > num_nodes) {
				throw a_loc.error("node " + std::to_string(v) + " does not exist",
				                  number);
			}
		}
		if (graph_of[static_cast<std::size_t>(r - 1)] !=
		    graph_of[static_cast<std::size_t>(c - 1)]) {
			throw a_loc.error("nodes " + std::to_string(r) + " and " +
			                      std::to_string(c) + " are in different graphs",
			                  number);
		}
		pairs.push_back({number, r - 1, c - 1});
	}

	std::vector<std::optional<std::string>> elabels(pairs.size());
	if (file_exists(path("edge_labels"))) {
		const auto values = column(path("edge_labels"));
		if (values.size() != pairs.size()) {
			throw Location(path("edge_labels"))
			    .error(std::to_string(values.size()) + " labels for " +
				           std::to_string(pairs.size()) + " edges",
				       0);
		}
		for (std::size_t i = 0; i < values.size(); ++i) {
			elabels[i] = values[i];
		}
	}

	// Every edge must be listed in both directions, with the same label.
	using Key = std::tuple<int, int, std::optional<std::string>>;
	std::map<Key, long> balance;
	std::vector<Key> order;
	for (std::size_t i = 0; i < pairs.size(); ++i) {
		const auto& p = pairs[i];
		if (p.r == p.c) {
			continue;
		}
		Key key = p.r < p.c ? Key{p.r, p.c, elabels[i]} : Key{p.c, p.r, elabels[i]};
		if (!balance.count(key)) {
			order.push_back(key);
		}
		balance[key] += p.r < p.c ? 1 : -1;
	}
	for (const Key& key : order) {
		if (balance[key] != 0) {
			throw a_loc.error("the edge between nodes " +
			                      std::to_string(std::get<0>(key) + 1) + " and " +
			                      std::to_string(std::get<1>(key) + 1) +
			                      " is not listed in both directions (or with the same "
			                      "label both ways)",
			                  0);
		}
	}

	std::vector<std::vector<Edge>> edges(sizes.size());
	for (std::size_t i = 0; i < pairs.size(); ++i) {
		const auto& p = pairs[i];
		if (p.r > p.c) {
			continue;
		}
		std::vector<int> labels;
		if (elabels[i]) {
			labels.push_back(asm_.label(Part::undirected, *elabels[i]));
		}
		edges[static_cast<std::size_t>(graph_of[static_cast<std::size_t>(p.r)])]
		    .push_back(Edge::undirected({local[static_cast<std::size_t>(p.r)],
			                             local[static_cast<std::size_t>(p.c)]},
			                            labels));
	}

	for (std::size_t gid = 0; gid < sizes.size(); ++gid) {
		asm_.add(sizes[gid], vlabels[gid], edges[gid],
		         name + ", graph " + std::to_string(gid + 1));
	}
	return asm_.build(false);
}

} // namespace itgm::io

#include "itgm/mining/state.hpp"

#include <algorithm>
#include <set>

#include "itgm/detail/text.hpp"
#include "itgm/mining/detail/state.hpp"

namespace itgm::mining {

namespace files = itgm::detail;

std::map<int, std::shared_ptr<const Graph>> SearchState::graphs() const {
	std::map<int, std::shared_ptr<const Graph>> out;
	for (const Known& x : waiting) {
		out.emplace(x.id, x.graph);
	}
	for (const auto& shortlist : best) {
		for (const Scored& x : shortlist) {
			out.emplace(x.first.id, x.first.graph);
		}
	}
	return out;
}

namespace detail {

namespace {

const std::string none = "-";
const std::string separator = " / ";

std::string optional_text(const std::optional<int>& x) {
	return x ? std::to_string(*x) : none;
}

std::string optional_text(const std::optional<double>& x) {
	return x ? files::float_repr(*x) : none;
}

std::string bits_text(double x, bool theoretical) {
	return theoretical ? files::float_repr(x) : files::format_fixed(x, 0);
}

// Numbers after another one.
std::string after(int first, const std::vector<int>& numbers) {
	std::string out = std::to_string(first);
	for (int x : numbers) {
		out += " " + std::to_string(x);
	}
	return out;
}

std::string scored_text(const MinedPattern& p, bool theoretical) {
	std::string out = std::to_string(p.id) + " " +
	                  bits_text(p.pattern_length, theoretical) + " " +
	                  bits_text(p.data_length, theoretical) + " " +
	                  (p.optimal ? "1 " : "0 ") + optional_text(p.importance);
	for (const compression::Instance& x : p.instances) {
		std::vector<int> row = x.vertices;
		row.insert(row.end(), x.edges.begin(), x.edges.end());
		out += separator + files::join_ints(row, " ");
	}
	return out;
}

} // namespace

Lines state_lines(const SearchState& state, const std::vector<std::string>& lists,
                  bool theoretical, bool collection) {
	Lines lines = {{"extended", std::to_string(state.extended)},
	               {"skipped", std::to_string(state.skipped)}};
	if (state.starting) {
		lines.emplace_back("starting", "");
	}
	for (const FoundPattern& x : state.found) {
		lines.emplace_back("pattern", std::to_string(x.size) + " " +
		                                  std::to_string(x.num_instances) + " " +
		                                  bits_text(x.mdl, theoretical) + " " +
		                                  optional_text(x.importance) + " " +
		                                  files::join_ints(x.smallest, " "));
	}
	std::vector<int> ids;
	if (collection) {
		for (const FoundPattern& x : state.found) {
			ids.push_back(static_cast<int>(x.num_graphs));
		}
		lines.emplace_back("graphs", files::join_ints(ids, " "));
		ids.clear();
	}
	for (const Known& x : state.waiting) {
		ids.push_back(x.id);
	}
	lines.emplace_back("waiting", files::join_ints(ids, " "));
	for (const Known& x : state.waiting) {
		if (x.generators) {
			std::string text = std::to_string(x.id);
			for (const Permutation& a : *x.generators) {
				text += separator + files::join_ints(a, " ");
			}
			lines.emplace_back("automorphisms", std::move(text));
		}
	}
	for (std::size_t size = 0; size < state.best.size(); ++size) {
		ids.clear();
		for (const auto& x : state.best[size]) {
			ids.push_back(x.first.id);
		}
		lines.emplace_back("best", after(static_cast<int>(size), ids));
		for (const auto& x : state.best[size]) {
			lines.emplace_back("first", scored_text(x.first, theoretical));
			if (x.second) {
				lines.emplace_back("second", scored_text(*x.second, theoretical));
			}
		}
	}
	if (const auto& walks = state.walks) {
		lines.emplace_back("random", std::to_string(walks->random) + " " +
		                                 optional_text(walks->at) + " " +
		                                 optional_text(walks->next));
		lines.emplace_back("start", files::join_ints(walks->start, " "));
		for (const auto& [id, children] : walks->children) {
			lines.emplace_back("open", after(id, children));
		}
	}
	for (const std::string& name : lists) {
		lines.emplace_back("lists", name);
	}
	return lines;
}

std::pair<SearchState, std::vector<std::string>>
parse_state(const Values& values, const Lines& lines,
            const std::function<Dataset()>& read_graphs, const Progress& progress,
            bool collection) {
	std::pair<SearchState, std::vector<std::string>> out;
	SearchState& state = out.first;
	std::vector<std::string>& names = out.second;
	state.uncompressed = progress.uncompressed;
	state.sizes = progress.sizes;
	state.extended = static_cast<std::size_t>(values.number(values.text("extended")));
	state.skipped = static_cast<std::size_t>(values.number(values.text("skipped")));
	state.starting = values.all().count("starting") != 0;

	const auto parts_of = [&](const std::string& text, std::size_t least) {
		auto fields = files::split_ws(text);
		if (fields.size() < least) {
			throw values.damaged("a line ends too early");
		}
		return fields;
	};
	const auto optional_int = [&](const std::string& text) {
		return text == none ? std::nullopt : std::optional<int>(values.small(text));
	};
	const auto optional_real = [&](const std::string& text) {
		return text == none ? std::nullopt : std::optional<double>(values.real(text));
	};
	// The numbers after the first one of a line.
	const auto rest_of = [&](const std::string& text) {
		std::vector<int> numbers = values.ints(text);
		if (numbers.empty()) {
			throw values.damaged("a line ends too early");
		}
		const int first = numbers.front();
		numbers.erase(numbers.begin());
		return std::make_pair(first, std::move(numbers));
	};

	std::map<int, std::vector<Permutation>> generators;
	std::vector<std::vector<int>> shortlists;
	std::map<int, std::string> first;
	std::map<int, std::string> second;
	std::map<int, std::vector<int>> children;
	for (const auto& [key, value] : lines) {
		if (key == "pattern") {
			const auto fields = parts_of(value, 5);
			FoundPattern x;
			x.size = values.small(fields[0]);
			x.num_instances = static_cast<std::size_t>(values.number(fields[1]));
			x.mdl = values.real(fields[2]);
			x.importance = optional_real(fields[3]);
			for (std::size_t i = 4; i < fields.size(); ++i) {
				x.smallest.push_back(values.small(fields[i]));
			}
			state.found.push_back(std::move(x));
		} else if (key == "automorphisms") {
			const auto rows = split_at(value, separator);
			auto& known = generators[values.small(rows[0])];
			for (std::size_t i = 1; i < rows.size(); ++i) {
				known.push_back(values.ints(rows[i]));
			}
		} else if (key == "best") {
			auto [size, ids] = rest_of(value);
			if (static_cast<std::size_t>(size) != shortlists.size()) {
				throw values.damaged("a size is missing");
			}
			shortlists.push_back(std::move(ids));
		} else if (key == "first" || key == "second") {
			(key == "first" ? first : second)[values.small(parts_of(value, 5)[0])] =
			    value;
		} else if (key == "open") {
			auto [id, ids] = rest_of(value);
			children[id] = std::move(ids);
		} else if (key == "lists") {
			names.push_back(value);
		}
	}

	if (collection) {
		const std::vector<int> counts = values.ints(values.text("graphs"));
		if (counts.size() != state.found.size()) {
			throw values.damaged("it does not count the graphs of every pattern");
		}
		for (std::size_t i = 0; i < counts.size(); ++i) {
			state.found[i].num_graphs = static_cast<std::size_t>(counts[i]);
		}
	}

	const std::vector<int> waiting = values.ints(values.text("waiting"));
	std::set<int> ids(waiting.begin(), waiting.end());
	for (const auto& shortlist : shortlists) {
		ids.insert(shortlist.begin(), shortlist.end());
	}
	std::map<int, std::shared_ptr<const Graph>> by_id;
	if (!ids.empty()) {
		const auto graphs = std::make_shared<const Dataset>(read_graphs());
		if (ids.size() != graphs->size() ||
		    static_cast<std::size_t>(*ids.rbegin()) >= state.found.size()) {
			throw values.damaged("it does not fit " + search_graphs_file);
		}
		for (int id : ids) {
			by_id.emplace(
			    id, std::shared_ptr<const Graph>(graphs, &(*graphs)[by_id.size()]));
		}
	}
	for (int id : waiting) {
		Known x{id, by_id.at(id), std::nullopt};
		const auto known = generators.find(id);
		if (known != generators.end()) {
			x.generators = std::move(known->second);
		}
		state.waiting.push_back(std::move(x));
	}

	const auto scored = [&](int id, const std::string& text) {
		const auto rows = split_at(text, separator);
		const auto fields = parts_of(rows[0], 5);
		const FoundPattern& x = state.found[static_cast<std::size_t>(id)];
		MinedPattern p;
		p.id = id;
		p.graph = by_id.at(id);
		p.size = x.size;
		p.pattern_length = values.real(fields[1]);
		p.data_length = values.real(fields[2]);
		p.uncompressed = state.uncompressed;
		p.num_instances = x.num_instances;
		p.num_graphs = x.num_graphs;
		p.optimal = fields[3] == "1";
		p.importance = optional_real(fields[4]);
		const int n = p.graph->num_vertices();
		for (std::size_t i = 1; i < rows.size(); ++i) {
			const std::vector<int> row = values.ints(rows[i]);
			if (row.size() < static_cast<std::size_t>(n)) {
				throw values.damaged("an instance has too few vertices");
			}
			p.instances.emplace_back(std::vector<int>(row.begin(), row.begin() + n),
			                         std::vector<int>(row.begin() + n, row.end()));
		}
		return p;
	};
	for (const auto& shortlist : shortlists) {
		auto& best = state.best.emplace_back();
		for (int id : shortlist) {
			const auto one = first.find(id);
			const auto two = second.find(id);
			if (one == first.end()) {
				throw values.damaged("pattern " + std::to_string(id) + " has no score");
			}
			best.push_back({scored(id, one->second), std::nullopt});
			if (two != second.end()) {
				best.back().second = scored(id, two->second);
			}
		}
	}

	if (values.all().count("random") != 0) {
		const auto fields = parts_of(values.text("random"), 3);
		state.walks = Walks{values.number(fields[0]), optional_int(fields[1]),
		                    optional_int(fields[2]), values.ints(values.text("start")),
		                    std::move(children)};
	}
	return out;
}

} // namespace detail

} // namespace itgm::mining

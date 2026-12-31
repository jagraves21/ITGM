#include "itgm/mining/settings.hpp"

#include <algorithm>
#include <cctype>
#include <initializer_list>
#include <limits>

#include "itgm/detail/checksums.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::mining {

namespace {

void check_int(const char* name, int value, int least) {
	if (value < least) {
		throw MiningError(std::string(name) + " must be an int >= " +
		                  std::to_string(least) + ", got " + std::to_string(value));
	}
}

// The value called name among values, which name_of names.
template <typename T, std::size_t N>
T from_name(const char* what, const std::string& name, const T (&values)[N],
            const char* (*name_of)(T)) {
	std::string names;
	for (T value : values) {
		if (name == name_of(value)) {
			return value;
		}
		names += (names.empty() ? "" : ", ") + detail::py_repr(name_of(value));
	}
	throw MiningError("unknown " + std::string(what) + " " + detail::py_repr(name) +
	                  "; expected one of " + names);
}

} // namespace

const char* automorphisms_name(Automorphisms automorphisms) {
	return automorphisms == Automorphisms::canonical ? "canonical" : "lookup";
}

Automorphisms automorphisms_from_name(const std::string& name) {
	return from_name("automorphisms", name, automorphism_sources, &automorphisms_name);
}

const char* save_instances_name(SaveInstances save_instances) {
	switch (save_instances) {
	case SaveInstances::none:
		return "none";
	case SaveInstances::chosen:
		return "chosen";
	case SaveInstances::all:
		return "all";
	}
	return "";
}

SaveInstances save_instances_from_name(const std::string& name) {
	return from_name("save_instances", name, save_instances_choices,
	                 &save_instances_name);
}

const char* search_name(SearchBy search) {
	switch (search) {
	case SearchBy::breadth_first:
		return "breadth-first";
	case SearchBy::beam:
		return "beam";
	case SearchBy::depth_first:
		return "depth-first";
	case SearchBy::best_first:
		return "best-first";
	case SearchBy::random:
		return "random";
	case SearchBy::branch_and_bound:
		return "branch-and-bound";
	}
	return "";
}

SearchBy search_from_name(const std::string& name) {
	constexpr std::size_t offered = std::size(searches);
	SearchBy all[offered + 1] = {};
	std::copy(std::begin(searches), std::end(searches), std::begin(all));
	all[offered] = SearchBy::branch_and_bound;
	return from_name("search", name, all, &search_name);
}

bool Settings::has_second_stage() const {
	return selection == SelectBy::two_stage && search != SearchBy::branch_and_bound;
}

int Settings::usual_rescore() const {
	if (search != SearchBy::beam) {
		return default_rescore;
	}
	const int width = beam_width.value_or(default_beam_width);
	const int most = std::numeric_limits<int>::max();
	return std::max(default_rescore, width > most / 2 ? most : 2 * width);
}

void Settings::check() const {
	check_int("top_k", top_k, 1);
	check_int("min_instances", min_instances, 1);
	check_int("min_graphs", min_graphs, 1);
	if (max_size) {
		check_int("max_size", *max_size, 0);
	}
	if (max_disk && *max_disk < 1) {
		check_int("max_disk", 0, 1);
	}
	if (search == SearchBy::branch_and_bound) {
		const std::string start = "a " + std::string(search_name(search)) + " search ";
		if (!max_size) {
			throw MiningError(start + "needs a max_size");
		}
		if (mode != compression::Mode::lossless) {
			throw MiningError(start + "needs the lossless mode");
		}
		const char* wrong = importance        ? "importance"
		                    : filter          ? "filter"
		                    : extension_graph ? "extension_graph"
		                                      : nullptr;
		if (wrong != nullptr) {
			throw MiningError(start + "cannot have " + wrong);
		}
	}
	if (beam_width) {
		if (search != SearchBy::beam) {
			throw MiningError("beam_width is only for search=\"beam\"");
		}
		check_int("beam_width", *beam_width, 1);
	}
	if (max_patterns) {
		if (!one_at_a_time(search)) {
			throw MiningError(
			    "max_patterns is only for a depth-first, best-first or random search");
		}
		check_int("max_patterns", *max_patterns, 1);
	}
	if (search != SearchBy::random && (draws || seed)) {
		throw MiningError(std::string(draws ? "draws" : "seed") +
		                  " is only for search=\"random\"");
	}
	if (draws) {
		check_int("draws", *draws, 1);
		if (*draws > max_draws) {
			throw MiningError("draws must be at most " + std::to_string(max_draws) +
			                  ", got " + std::to_string(*draws));
		}
	}
	if (rescore) {
		if (search == SearchBy::branch_and_bound) {
			throw MiningError("a branch-and-bound search cannot have rescore");
		}
		if (selection != SelectBy::two_stage) {
			throw MiningError("rescore is only for selection=\"two-stage\"");
		}
		check_int("rescore", *rescore, 1);
	}
}

// -- as text ------------------------------------------------------------------------

namespace {

std::string yes_or_no(bool value) {
	return value ? "yes" : "no";
}

std::string lower(std::string text) {
	std::transform(text.begin(), text.end(), text.begin(),
	               [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
	return text;
}

template <typename T>
std::string number_or_none(const std::optional<T>& value) {
	return value ? std::to_string(*value) : "none";
}

std::string labels_key(Part part) {
	return std::string(part_name(part)) + "-labels";
}

FormatError unknown(const std::string& name) {
	return FormatError("a setting is missing or unknown: " + detail::py_repr(name));
}

// Reads settings by name.
class Reader {
public:
	explicit Reader(const std::map<std::string, std::string>& values)
	    : values_(values) {}

	const std::string& text(const std::string& name) const {
		const auto it = values_.find(name);
		if (it == values_.end()) {
			throw unknown(name);
		}
		return it->second;
	}
	bool flag(const std::string& name) const {
		const std::string& value = text(name);
		if (value != "yes" && value != "no") {
			throw unknown(value);
		}
		return value == "yes";
	}
	bool has(const std::string& name) const {
		return values_.count(name) != 0;
	}
	// A flag that is only written down when it is true.
	bool rare_flag(const std::string& name) const {
		return has(name) && flag(name);
	}
	std::uint64_t number(const std::string& name, std::uint64_t most) const {
		const std::string& value = text(name);
		if (!detail::is_digits(value)) {
			throw FormatError("a setting is wrong: invalid literal for int() with "
			                  "base 10: " +
			                  detail::py_repr(value));
		}
		std::uint64_t out = 0;
		for (char c : value) {
			const auto digit = static_cast<std::uint64_t>(c - '0');
			if (out > (most - digit) / 10) {
				throw FormatError("a setting is wrong: " + name + " " + value +
				                  " is too large");
			}
			out = 10 * out + digit;
		}
		return out;
	}
	int small(const std::string& name) const {
		return static_cast<int>(number(name, std::numeric_limits<int>::max()));
	}
	// The value among values that name_of gives the text.
	template <typename T, typename NameOf>
	T choice(const std::string& name, std::initializer_list<T> values,
	         NameOf name_of) const {
		const std::string& value = text(name);
		for (T x : values) {
			if (value == name_of(x)) {
				return x;
			}
		}
		throw unknown(value);
	}

private:
	const std::map<std::string, std::string>& values_;
};

} // namespace

std::vector<std::pair<std::string, std::string>> Settings::values() const {
	const GraphType& t = graph_type.value();
	std::vector<std::pair<std::string, std::string>> out = {
	    {"directedness", directedness_name(t.directedness)},
	    {"hyper", yes_or_no(t.hyper)},
	    {"multi", yes_or_no(t.multi)},
	    {"loops", yes_or_no(t.loops)},
	};
	for (Part part : parts) {
		out.emplace_back(labels_key(part), lower(labeling_name(t.labeling(part))));
	}
	const std::vector<std::pair<std::string, std::string>> rest = {
	    {"top-k", std::to_string(top_k)},
	    {"min-instances", std::to_string(min_instances)},
	    {"duplicates", duplicates_name(duplicates)},
	    {"automorphisms", automorphisms_name(automorphisms)},
	    {"selection", selection_name(selection)},
	    {"mode", compression::mode_name(mode)},
	    {"integer-code", codes::integer_code_name(config.integer_code)},
	    {"count-code", codes::count_code_name(config.count_code)},
	    {"canonical-form", codes::canonical_form_name(config.canonical_form)},
	    {"theoretical", yes_or_no(theoretical)},
	    {"save-instances", save_instances_name(save_instances)},
	    {"extension-graph", yes_or_no(extension_graph)},
	    {"max-size", number_or_none(max_size)},
	    {"max-disk", number_or_none(max_disk)},
	    {"combine", yes_or_no(combine)},
	};
	out.insert(out.end(), rest.begin(), rest.end());
	// These are only written down when they are true, so other runs look the same as
	// before there were such settings.
	if (importance) {
		out.emplace_back("importance", "yes");
	}
	if (filter) {
		out.emplace_back("filter", "yes");
	}
	if (!initial_patterns.empty()) {
		out.emplace_back("initial-patterns", "yes");
	}
	// Nor are these for a breadth-first search.
	if (search != SearchBy::breadth_first) {
		out.emplace_back("search", search_name(search));
	}
	if (search == SearchBy::beam) {
		out.emplace_back("beam-width",
		                 std::to_string(beam_width.value_or(default_beam_width)));
	}
	if (one_at_a_time(search)) {
		out.emplace_back("max-patterns",
		                 number_or_none(max_patterns || max_size
		                                    ? max_patterns
											: std::optional(default_max_patterns)));
	}
	if (search == SearchBy::random) {
		out.emplace_back("draws", std::to_string(draws.value_or(default_draws)));
		out.emplace_back("seed", std::to_string(seed.value_or(0)));
	}
	// Nor is this one when it is the default, as it always is for a single graph.
	if (min_graphs != 1) {
		out.emplace_back("min-graphs", std::to_string(min_graphs));
	}
	const int again = rescore.value_or(usual_rescore());
	if (has_second_stage() && again != first_rescore) {
		out.emplace_back("rescore", std::to_string(again));
	}
	return out;
}

Settings Settings::parse(const std::map<std::string, std::string>& values) {
	const Reader in(values);
	Settings s;
	try {
		GraphType t;
		t.directedness = in.choice<Directedness>(
		    "directedness",
		    {Directedness::undirected, Directedness::directed, Directedness::mixed},
		    directedness_name);
		t.hyper = in.flag("hyper");
		t.multi = in.flag("multi");
		t.loops = in.flag("loops");
		for (Part part : parts) {
			t.set_labeling(part,
			               in.choice<Labeling>(
			                   labels_key(part),
			                   {Labeling::none, Labeling::single, Labeling::multi},
			                   [](Labeling l) { return lower(labeling_name(l)); }));
		}
		s.graph_type = t;
		s.top_k = in.small("top-k");
		s.min_instances = in.small("min-instances");
		s.duplicates = duplicates_from_name(in.text("duplicates"));
		s.automorphisms = automorphisms_from_name(in.text("automorphisms"));
		s.selection = selection_from_name(in.text("selection"));
		s.mode = compression::mode_from_name(in.text("mode"));
		s.config.integer_code = codes::integer_code_from_name(in.text("integer-code"));
		s.config.count_code = codes::count_code_from_name(in.text("count-code"));
		s.config.canonical_form =
		    codes::canonical_form_from_name(in.text("canonical-form"));
		s.theoretical = in.flag("theoretical");
		s.save_instances = save_instances_from_name(in.text("save-instances"));
		s.extension_graph = in.flag("extension-graph");
		if (in.text("max-size") != "none") {
			s.max_size = in.small("max-size");
		}
		if (in.text("max-disk") != "none") {
			s.max_disk =
			    in.number("max-disk", std::numeric_limits<std::uint64_t>::max());
		}
		s.combine = in.flag("combine");
		s.importance = in.rare_flag("importance");
		s.filter = in.rare_flag("filter");
		if (in.has("search")) {
			s.search = search_from_name(in.text("search"));
		}
		if (in.has("beam-width")) {
			s.beam_width = in.small("beam-width");
		}
		if (in.has("max-patterns") && in.text("max-patterns") != "none") {
			s.max_patterns = in.small("max-patterns");
		}
		if (in.has("draws")) {
			s.draws = in.small("draws");
		}
		if (in.has("seed")) {
			s.seed = in.number("seed", std::numeric_limits<std::uint64_t>::max());
		}
		if (in.has("min-graphs")) {
			s.min_graphs = in.small("min-graphs");
		}
		if (in.has("rescore")) {
			s.rescore = in.small("rescore");
		} else if (s.has_second_stage()) {
			s.rescore = first_rescore;
		}
		s.check();
	} catch (const FormatError&) {
		throw;
	} catch (const Error& e) {
		throw FormatError(std::string("a setting is wrong: ") + e.what());
	}
	return s;
}

std::uint64_t Settings::run_number(const std::string& data_text,
                                   const std::string& initial_text) const {
	Settings plain = *this;
	plain.max_size.reset();
	plain.max_patterns.reset();
	plain.max_disk.reset();
	plain.combine = false;
	std::string text;
	for (const auto& [name, value] : plain.values()) {
		text += name + " " + value + "\n";
	}
	text += data_text + initial_text;
	return std::uint64_t{detail::crc32(text)} << 32 | detail::adler32(text);
}

} // namespace itgm::mining

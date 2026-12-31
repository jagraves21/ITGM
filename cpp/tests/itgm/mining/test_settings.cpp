// Tests for cpp/src/itgm/mining/settings.cpp
#include <limits>

#include "itgm/mining/settings.hpp"

#include "mining_support.hpp"

using namespace itgm::mining;
using itgm_test::mining_error;

TEST_CASE("names") {
	for (Automorphisms a : automorphism_sources) {
		CHECK(automorphisms_from_name(automorphisms_name(a)) == a);
	}
	for (SaveInstances s : save_instances_choices) {
		CHECK(save_instances_from_name(save_instances_name(s)) == s);
	}
	for (SearchBy s : searches) {
		CHECK(search_from_name(search_name(s)) == s);
	}
	CHECK(mining_error([] { search_from_name("x"); }) ==
	      "unknown search 'x'; expected one of 'breadth-first', 'beam', 'depth-first', "
	      "'best-first', 'random', 'branch-and-bound'");
	CHECK(mining_error([] { automorphisms_from_name("x"); }) ==
	      "unknown automorphisms 'x'; expected one of 'canonical', 'lookup'");
	CHECK(mining_error([] { save_instances_from_name("x"); }) ==
	      "unknown save_instances 'x'; expected one of 'none', 'chosen', 'all'");
}

TEST_CASE("numbers that are too small") {
	Settings s;
	CHECK(mining_error([&] { s.check(); }) == "no error");
	s.beam_width = 3;
	CHECK(mining_error([&] { s.check(); }) == "beam_width is only for search=\"beam\"");
	s.search = SearchBy::beam;
	CHECK(mining_error([&] { s.check(); }) == "no error");
	s.beam_width = 0;
	CHECK(mining_error([&] { s.check(); }) == "beam_width must be an int >= 1, got 0");
	s.beam_width.reset();
	s.max_patterns = 0;
	CHECK(mining_error([&] { s.check(); }) ==
	      "max_patterns is only for a depth-first, best-first or random search");
	s.search = SearchBy::depth_first;
	CHECK(mining_error([&] { s.check(); }) ==
	      "max_patterns must be an int >= 1, got 0");
	s.max_patterns.reset();
	s.seed = 3;
	CHECK(mining_error([&] { s.check(); }) == "seed is only for search=\"random\"");
	s.draws = 0;
	CHECK(mining_error([&] { s.check(); }) == "draws is only for search=\"random\"");
	s.search = SearchBy::random;
	CHECK(mining_error([&] { s.check(); }) == "draws must be an int >= 1, got 0");
	s.draws = max_draws + 1;
	CHECK(mining_error([&] { s.check(); }) == "draws must be at most 1000, got 1001");
	s.draws = max_draws;
	CHECK(mining_error([&] { s.check(); }) == "no error");
	s.max_size = -1;
	CHECK(mining_error([&] { s.check(); }) == "max_size must be an int >= 0, got -1");
	s.min_graphs = 0;
	CHECK(mining_error([&] { s.check(); }) == "min_graphs must be an int >= 1, got 0");
	s.min_instances = 0;
	CHECK(mining_error([&] { s.check(); }) ==
	      "min_instances must be an int >= 1, got 0");
	s.top_k = 0;
	CHECK(mining_error([&] { s.check(); }) == "top_k must be an int >= 1, got 0");
}

TEST_CASE("settings read back") {
	std::vector<Settings> all(6);
	all[0].graph_type = itgm::GraphType();
	all[1].graph_type = itgm::GraphType::general();
	all[2] = all[3] = all[4] = all[5] = all[0];
	Settings& s = all[1];
	s.top_k = 3;
	s.min_instances = 1;
	s.duplicates = Duplicates::backward;
	s.automorphisms = Automorphisms::lookup;
	s.selection = SelectBy::exact;
	s.mode = itgm::compression::Mode::lossless_ports;
	s.config.integer_code = itgm::codes::IntegerCode::omega;
	s.config.canonical_form = itgm::codes::CanonicalForm::lexmin;
	s.theoretical = s.extension_graph = s.combine = s.importance = s.filter = true;
	s.save_instances = SaveInstances::all;
	s.max_size = 7;
	s.max_disk = 20'000'000'000;
	s.search = SearchBy::beam;
	s.beam_width = 8;
	all[2].search = SearchBy::depth_first;
	all[2].max_size = 3;
	all[4].search = SearchBy::best_first;
	all[4].max_patterns = 5;
	all[5].search = SearchBy::random;
	all[5].max_patterns = 5;
	all[5].draws = 3;
	all[5].min_graphs = 4;
	all[5].seed = 18446744073709551615U;
	all[2].graph_type->vertex_labeling = itgm::Labeling::single;
	all[3].graph_type->directedness = itgm::Directedness::directed;
	for (const Settings& x : all) {
		const auto values = x.values();
		const Settings again = Settings::parse({values.begin(), values.end()});
		CHECK(again.values() == values);
		CHECK(again.graph_type == x.graph_type);
		CHECK(again.max_disk == x.max_disk);
		CHECK(again.search == x.search);
		CHECK(again.beam_width == x.beam_width);
		CHECK(again.max_patterns == x.max_patterns);
		CHECK(again.draws == x.draws);
		CHECK(again.min_graphs == x.min_graphs);
		CHECK(again.seed == x.seed);
		CHECK(again.has_second_stage() == again.rescore.has_value());
	}
	CHECK(all[0].values().size() == 23);
	CHECK(s.values().size() == 26);
}

TEST_CASE("how many patterns are scored again") {
	Settings s;
	s.graph_type = itgm::GraphType();
	const auto last = [&] { return s.values().back(); };
	CHECK(last() == std::pair<std::string, std::string>("rescore", "50"));
	s.search = SearchBy::beam;
	CHECK(s.usual_rescore() == 100);
	s.beam_width = 3;
	CHECK(last().second == "50");
	s.beam_width = 70;
	CHECK(last().second == "140");
	s.beam_width = std::numeric_limits<int>::max();
	CHECK(s.usual_rescore() == *s.beam_width);
	s.search = SearchBy::breadth_first;
	s.beam_width.reset();
	s.rescore = 10;
	const auto values = s.values();
	CHECK(last().first != "rescore");
	// A folder without the number is from before it was a setting.
	CHECK(Settings::parse({values.begin(), values.end()}).rescore == 10);
	s.rescore = 0;
	CHECK(mining_error([&] { s.check(); }) == "rescore must be an int >= 1, got 0");
	s.rescore = 5;
	s.selection = SelectBy::greedy;
	CHECK(mining_error([&] { s.check(); }) ==
	      "rescore is only for selection=\"two-stage\"");
	s = Settings();
	s.rescore = 5;
	s.search = SearchBy::branch_and_bound;
	s.max_size = 3;
	CHECK(mining_error([&] { s.check(); }) ==
	      "a branch-and-bound search cannot have rescore");
}

TEST_CASE("the run number") {
	Settings s;
	s.graph_type = itgm::GraphType();
	s.rescore = 10; // which is not written down
	const auto number = s.run_number("data");
	CHECK(s.run_number("other") != number);
	s.max_size = 3;
	s.max_disk = 10;
	s.combine = true;
	CHECK(s.run_number("data") == number);
	s.top_k = 11;
	CHECK(s.run_number("data") != number);
	const auto before = s.run_number("data", "patterns");
	s.initial_patterns = {itgm::Graph(1)};
	CHECK(s.values().back() ==
	      std::pair<std::string, std::string>("initial-patterns", "yes"));
	CHECK(s.run_number("data", "patterns") != before);
	CHECK(s.run_number("data", "patterns") != s.run_number("data", "others"));
}

TEST_CASE("damaged settings") {
	Settings plain;
	plain.graph_type = itgm::GraphType();
	const auto error = [&](const std::string& name, const std::string& value) {
		const auto lines = plain.values();
		std::map<std::string, std::string> values(lines.begin(), lines.end());
		if (value.empty()) {
			values.erase(name);
		} else {
			values[name] = value;
		}
		try {
			Settings::parse(values);
		} catch (const itgm::FormatError& e) {
			return std::string(e.what());
		}
		return std::string("no error");
	};
	CHECK(error("top-k", "4") == "no error");
	CHECK(error("mode", "") == "a setting is missing or unknown: 'mode'");
	CHECK(error("hyper", "maybe") == "a setting is missing or unknown: 'maybe'");
	CHECK(error("top-k", "x") == "a setting is wrong: invalid literal for int() with "
	                             "base 10: 'x'");
	CHECK(error("top-k", "99999999999") ==
	      "a setting is wrong: top-k 99999999999 is too large");
	CHECK(error("top-k", "0") ==
	      "a setting is wrong: top_k must be an int >= 1, got 0");
	CHECK(error("max-disk", "0") ==
	      "a setting is wrong: max_disk must be an int >= 1, got 0");
	CHECK(error("selection", "best").find("a setting is wrong: unknown selection") ==
	      0);
}

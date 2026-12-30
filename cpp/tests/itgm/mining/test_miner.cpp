// Tests for cpp/src/itgm/mining/miner.cpp
#include <new>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/mining/miner.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::complete;
using itgm_test::cycle;
using itgm_test::json;
using itgm_test::mining_error;
using itgm_test::undirected;

namespace {

// The settings and functions of a search in the shared vectors.
Settings settings_of(const json& c) {
	const json& how = c.at("settings");
	Settings s;
	s.top_k = how.at("top_k");
	if (!how.at("max_size").is_null()) {
		s.max_size = how.at("max_size").get<int>();
	}
	s.min_instances = how.at("min_instances");
	s.min_graphs = how.value("min_graphs", 1);
	s.duplicates = duplicates_from_name(how.at("duplicates"));
	s.automorphisms = automorphisms_from_name(how.at("automorphisms"));
	s.selection = selection_from_name(how.at("selection"));
	s.mode = compression::mode_from_name(how.at("mode"));
	s.theoretical = how.at("theoretical");
	s.save_instances = SaveInstances::all;
	s.extension_graph = true;
	if (how.contains("search")) {
		s.search = search_from_name(how.at("search"));
	}
	if (how.contains("beam_width")) {
		s.beam_width = how.at("beam_width").get<int>();
	}
	if (how.contains("rescore")) {
		s.rescore = how.at("rescore").get<int>();
	}
	if (how.contains("max_patterns") && !how.at("max_patterns").is_null()) {
		s.max_patterns = how.at("max_patterns").get<int>();
	}
	if (how.contains("seed")) {
		s.draws = how.at("draws").get<int>();
		s.seed = how.at("seed").get<std::uint64_t>();
	}
	if (c.contains("initial")) {
		for (const std::string text : c.at("initial")) {
			s.initial_patterns.push_back(itgm_test::graph_from(text));
		}
	}
	return s;
}

Hooks hooks_of(const json& names) {
	Hooks out;
	for (const std::string name : names) {
		if (name == "importance") {
			out.importance = [](const Candidate& c) {
				return static_cast<double>(c.num_instances()) - c.size() / 4.0;
			};
		} else if (name == "spread") {
			out.importance = [](const Candidate& c) {
				return static_cast<double>(c.num_graphs()) + c.size() / 4.0;
			};
		} else {
			REQUIRE(name == "filter");
			out.filter = [](const Candidate& c) {
				const Verdict verdicts[] = {Verdict::keep, Verdict::hide, Verdict::keep,
				                            Verdict::prune};
				return verdicts[(c.num_instances() +
				                 static_cast<std::size_t>(c.graph()->num_vertices())) %
				                4];
			};
		}
	}
	return out;
}

std::vector<std::string> lines(const std::vector<compression::Instance>& list) {
	std::vector<std::string> out;
	for (const auto& x : list) {
		out.push_back(itgm_test::line_of(x));
	}
	return out;
}

std::vector<int> ids(const std::vector<MinedPattern>& patterns) {
	std::vector<int> out;
	for (const MinedPattern& p : patterns) {
		out.push_back(p.id);
	}
	return out;
}

void check_result(const MiningResult& result, const json& c) {
	CHECK(itgm_test::close(result.uncompressed, c.at("uncompressed")));
	CHECK(result.complete == c.at("complete").get<bool>());
	CHECK(result.stopped == c.at("stopped").get<std::string>());
	REQUIRE(result.sizes.size() == c.at("sizes").size());
	CHECK(result.largest_size == static_cast<int>(result.sizes.size()) - 1);
	for (std::size_t i = 0; i < result.sizes.size(); ++i) {
		CHECK(json{result.sizes[i].patterns, result.sizes[i].instances} ==
		      c.at("sizes")[i]);
	}
	CHECK(ids(result.patterns) == c.at("best").get<std::vector<int>>());
	std::vector<std::string> links;
	for (const auto& [parent, child] : result.extension_graph->links) {
		links.push_back(std::to_string(parent) + " " + std::to_string(child));
	}
	CHECK(links == c.at("links").get<std::vector<std::string>>());
	const auto& patterns = result.extension_graph->patterns;
	REQUIRE(patterns.size() == c.at("patterns").size());
	for (std::size_t i = 0; i < patterns.size(); ++i) {
		const MinedPattern& p = patterns[i];
		const json& q = c.at("patterns")[i];
		CAPTURE(i);
		CHECK(p.id == static_cast<int>(i));
		const Graph graph = itgm_test::graph_from(q.at("graph"));
		CHECK(p.graph->edges() == graph.edges());
		CHECK(p.graph->vertex_labels() == graph.vertex_labels());
		CHECK(p.size == q.at("size").get<int>());
		CHECK(itgm_test::close(p.pattern_length, q.at("pattern_length")));
		CHECK(itgm_test::close(p.data_length, q.at("data_length")));
		CHECK(p.optimal == q.at("optimal").get<bool>());
		CHECK(p.importance.has_value() == !q.at("importance").is_null());
		if (p.importance) {
			CHECK(*p.importance == q.at("importance").get<double>());
		}
		CHECK(p.hidden == q.at("hidden").get<bool>());
		CHECK(lines(p.instances) == q.at("chosen").get<std::vector<std::string>>());
		const auto all = lines(result.instances.at(p.id)->instances());
		CHECK(all == q.at("instances").get<std::vector<std::string>>());
		CHECK(all.size() == p.num_instances);
	}
}

} // namespace

TEST_CASE("searches match the shared vectors, pattern for pattern") {
	const auto file = itgm_test::load_vectors("mining/searches.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("settings").dump());
		check_result(mine(itgm_test::graph_from(c.at("data")), settings_of(c),
		                  hooks_of(c.at("functions"))),
		             c);
	}
}

TEST_CASE("searches of collections match the shared vectors") {
	const auto file = itgm_test::load_vectors("mining/collections.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("settings").dump());
		const auto result = mine(itgm_test::dataset_from(c.at("data")), settings_of(c),
		                         hooks_of(c.at("functions")));
		check_result(result, c);
		const auto& patterns = result.extension_graph->patterns;
		for (std::size_t i = 0; i < patterns.size(); ++i) {
			const json& q = c.at("patterns")[i];
			CHECK(patterns[i].num_graphs == q.at("num_graphs").get<std::size_t>());
			const auto by_graph = result.by_graph(patterns[i].instances);
			REQUIRE(by_graph.size() == q.at("by_graph").size());
			for (std::size_t g = 0; g < by_graph.size(); ++g) {
				CHECK(lines(by_graph[g]) ==
				      q.at("by_graph")[g].get<std::vector<std::string>>());
			}
		}
	}
}

TEST_CASE("min_graphs must fit the data") {
	Settings s;
	s.min_graphs = 2;
	CHECK(mining_error([&] { mine(cycle(3), s); }) ==
	      "min_graphs is 2, but the data has 1 graph");
	s.min_graphs = 3;
	const Dataset two(std::vector<Graph>{cycle(3), cycle(3)});
	CHECK(mining_error([&] { mine(two, s); }) ==
	      "min_graphs is 3, but the data has 2 graphs");
	s.min_graphs = 2;
	s.max_size = 3;
	Hooks by_size;
	by_size.importance = [](const Candidate& c) {
		const auto lists = c.by_graph(c.all_instances()->instances());
		CHECK(lists.size() == 2);
		CHECK(lists[0] == lists[1]);
		return static_cast<double>(c.size());
	};
	const auto best = mine(two, s, by_size).patterns.at(0);
	CHECK(best.size == 3);
	CHECK(best.num_instances == 2);
	CHECK(best.num_graphs == 2);
}

TEST_CASE("the graphs must be labeled alike") {
	const Graph plain = cycle(3);
	const Graph labeled(3, plain.edges(), std::vector<IntSet>{{0}, {0}, {0}});
	CHECK_THROWS_AS(mine(Dataset(std::vector<Graph>{labeled, plain})), GraphError);
}

TEST_CASE("a search goes on from a checkpoint") {
	const auto file = itgm_test::load_vectors("mining/searches.json");
	for (const auto& c : file.at("cases")) {
		const Graph data = itgm_test::graph_from(c.at("data"));
		const Settings settings = settings_of(c);
		if (one_at_a_time(settings.search)) {
			continue; // these have no checkpoints
		}
		const int last = static_cast<int>(c.at("sizes").size()) - 1;
		const auto store = std::make_shared<MemoryStore>(MemoryStore::Keep::all);
		auto miner =
		    std::make_unique<Miner>(data, settings, hooks_of(c.at("functions")), store);
		while (miner->size() < last) {
			miner->step();
			Checkpoint at = miner->checkpoint();
			miner = std::make_unique<Miner>(data, settings, hooks_of(c.at("functions")),
			                                store, std::move(at));
		}
		check_result(miner->result(c.at("complete").get<bool>(), c.at("stopped")), c);
	}
}

TEST_CASE("every setting gives the same patterns") {
	std::mt19937 rng(2);
	for (int tried = 0; tried < 30; ++tried) {
		const Graph data = itgm_test::random_graph(rng, 6, 8);
		CAPTURE(data.repr());
		std::optional<MiningResult> first;
		for (Duplicates d : duplicate_checks) {
			for (Automorphisms a : automorphism_sources) {
				Settings s;
				s.max_size = 3;
				s.min_instances = 1;
				s.duplicates = d;
				s.automorphisms = a;
				const auto result = mine(data, s);
				if (!first) {
					first = result;
				}
				CHECK(result.sizes == first->sizes);
				CHECK(ids(result.patterns) == ids(first->patterns));
				for (std::size_t i = 0; i < result.patterns.size(); ++i) {
					CHECK(result.patterns[i].graph->edges() ==
					      first->patterns[i].graph->edges());
					CHECK(result.patterns[i].mdl() == first->patterns[i].mdl());
				}
			}
		}
	}
}

TEST_CASE("a beam search") {
	Settings s;
	s.max_size = 4;
	s.min_instances = 1;
	const Graph data = itgm_test::star(3);
	s.search = SearchBy::beam;
	const auto wide = mine(data, s);
	CHECK(wide.origin->settings.beam_width == default_beam_width);
	CHECK(wide.exhaustive());

	std::mt19937 rng(5);
	int narrowed = 0;
	for (int tried = 0; tried < 30; ++tried) {
		const Graph graph = itgm_test::random_graph(rng, 7, 10);
		CAPTURE(graph.repr());
		s.search = SearchBy::breadth_first;
		s.beam_width.reset();
		const auto full = mine(graph, s);
		CHECK(full.exhaustive());
		s.search = SearchBy::beam;
		s.beam_width = 2;
		const auto store = std::make_shared<MemoryStore>();
		Miner m(graph, s, {}, store);
		while (!m.finished() && m.size() < 4) {
			m.step();
			CHECK(m.checkpoint().last.size() <= 2);
			CHECK(store->size() == m.checkpoint().last.size());
		}
		const auto part = m.result(true);
		if (part.exhaustive()) {
			CHECK(part.sizes == full.sizes);
			CHECK(ids(part.patterns) == ids(full.patterns));
		} else {
			++narrowed;
		}
		CHECK_FALSE(m.result(false).exhaustive());
	}
	CHECK(narrowed > 0);
}

TEST_CASE("extending one pattern at a time") {
	std::mt19937 rng(6);
	for (SearchBy search :
	     {SearchBy::depth_first, SearchBy::best_first, SearchBy::random}) {
		CAPTURE(search_name(search));
		for (int tried = 0; tried < 30; ++tried) {
			const Graph graph = itgm_test::random_graph(rng, 7, 10);
			CAPTURE(graph.repr());
			Settings s;
			s.max_size = 3;
			s.min_instances = 1;
			s.extension_graph = true;
			const auto full = mine(graph, s);
			s.search = search;
			const auto result = mine(graph, s);
			CHECK(result.exhaustive());
			CHECK(result.sizes == full.sizes);
			CHECK(result.stopped == full.stopped);
			CHECK(result.extension_graph->links.size() ==
			      full.extension_graph->links.size());
			REQUIRE(result.patterns.size() == full.patterns.size());
			for (std::size_t i = 0; i < full.patterns.size(); ++i) {
				CHECK(result.patterns[i].mdl() == full.patterns[i].mdl());
				CHECK(result.patterns[i].size == full.patterns[i].size);
			}

			s.extension_graph = false;
			const auto store = std::make_shared<MemoryStore>();
			Miner m(graph, s, {}, store);
			CHECK(mining_error([&] { m.skip(); }) == "there is no pattern to skip");
			for (int i = 0; !m.finished(); ++i) {
				CHECK(m.count_next() >= m.next_counts()[0].instances);
				if (i == 5) {
					m.skip();
				} else {
					m.step();
				}
			}
			CHECK(store->size() == 0);
		}
	}
	Settings s;
	CHECK(mining_error([&] { Miner(cycle(4), s).skip(); }) ==
	      "a breadth-first search cannot skip a pattern");
	s.search = SearchBy::best_first;
	s.min_instances = 1;
	CHECK(mine(cycle(9), s).origin->settings.max_patterns == default_max_patterns);
	s.max_patterns = 4;
	const auto part = mine(cycle(9), s);
	CHECK(part.stopped == "it reached max_patterns 4");
	CHECK_FALSE(part.complete);
	CHECK(part.sizes.size() == 4);
	Checkpoint at;
	at.sizes.push_back({1, 1});
	CHECK(mining_error([&] { Miner(cycle(9), s, {}, nullptr, at); }) ==
	      "a best-first search cannot start from a checkpoint");
	Hooks fails;
	fails.filter = [](const Candidate& c) -> Verdict {
		return c.size() < 2 ? Verdict::keep : throw std::bad_alloc();
	};
	Miner m(cycle(9), s, fails);
	m.step();
	CHECK_THROWS_AS(m.step(), std::bad_alloc);
	CHECK(mining_error([&] { m.step(); }) ==
	      "the search failed before, so it cannot go on");
	CHECK(mining_error([&] { mine(cycle(9), s, fails); }) ==
	      "out of memory after finding 2 patterns; use a smaller max_size or "
	      "max_patterns");
}

TEST_CASE("repeated triangles") {
	std::vector<IntSet> edges;
	for (int i = 0; i < 18; i += 3) {
		edges.push_back({i, i + 1});
		edges.push_back({i + 1, i + 2});
		edges.push_back({i, i + 2});
		edges.push_back(make_int_set({i + 2, (i + 3) % 18}, "vertices"));
	}
	Settings s;
	s.max_size = 5;
	const auto best = mine(undirected(18, edges), s).patterns.at(0);
	CHECK(codes::is_isomorphic(*best.graph, cycle(3)));
	CHECK(best.size == 3);
	CHECK(best.num_instances == 6);
	CHECK(best.instances.size() == 6);
	CHECK(best.optimal);
}

TEST_CASE("steps") {
	Settings s;
	s.min_instances = 1;
	const auto store = std::make_shared<MemoryStore>();
	Miner m(cycle(6), s, {}, store);
	CHECK(m.size() == -1);
	int size = 0;
	for (std::uint64_t bound : {6U, 6U, 12U, 12U, 12U, 12U, 6U}) {
		CHECK_FALSE(m.finished());
		CHECK(m.count_next() == bound);
		m.step();
		CHECK(m.size() == size++);
		CHECK_FALSE(m.result().complete);
		CHECK(store->size() == m.sizes().back().patterns);
	}
	m.step();
	CHECK(m.finished());
	CHECK(m.result().complete);
	CHECK(m.count_next() == 0);
	CHECK(store->size() == 0);
	CHECK(mining_error([&] { m.step(); }) == "the search is finished");
}

TEST_CASE("how far a search goes") {
	Settings s;
	s.max_size = 0;
	CHECK(mine(cycle(5), s).largest_size == 0);
	s.max_size.reset();
	const auto empty = mine(Graph(3), s);
	CHECK(empty.complete);
	CHECK(empty.largest_size == 1);
	CHECK(empty.stopped == "no larger pattern has enough instances");

	// A star of 150 edges has 11,175 pairs of them, each next to 148 others.
	s.min_instances = 1;
	const auto part = mine(itgm_test::star(150), s);
	CHECK_FALSE(part.complete);
	CHECK(part.largest_size == 2);
	CHECK(part.stopped == "size 3 may have more than 1,000,000 instances");
}

TEST_CASE("bad arguments, and running out of memory") {
	Settings s;
	s.top_k = 0;
	CHECK(mining_error([&] { mine(cycle(4), s); }) ==
	      "top_k must be an int >= 1, got 0");
	s.top_k = 1;
	s.graph_type = GraphType{};
	s.graph_type->directedness = Directedness::directed;
	CHECK_THROWS_AS(mine(cycle(4), s), GraphTypeError);
	s.graph_type.reset();
	s.max_size = 3;
	Hooks hooks;
	hooks.filter = [](const Candidate& c) -> Verdict {
		if (c.size() == 2) {
			throw std::bad_alloc();
		}
		return Verdict::keep;
	};
	CHECK(mining_error([&] { mine(cycle(8), s, hooks); }) ==
	      "out of memory while searching patterns of size 2; use a max_size of at "
	      "most 1");
}

TEST_CASE("which instances are kept") {
	Settings s;
	s.max_size = 2;
	s.top_k = 1;
	Hooks hooks;
	hooks.importance = [](const Candidate& c) { return c.size(); };
	CHECK(mine(cycle(8), s, hooks).instances.empty());
	s.save_instances = SaveInstances::all;
	const auto best = mine(cycle(8), s, hooks);
	REQUIRE(best.instances.size() == 1);
	CHECK(best.instances.at(best.patterns[0].id)->size() == 8);
	s.extension_graph = true;
	CHECK(mine(cycle(8), s, hooks).instances.size() == 3);
}

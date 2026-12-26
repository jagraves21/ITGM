// Tests for cpp/src/itgm/mining/hooks.cpp, and for searches with functions
#include <cmath>
#include <limits>
#include <stdexcept>

#include "itgm/mining/hooks.hpp"
#include "itgm/mining/miner.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::complete;
using itgm_test::cycle;
using itgm_test::mining_error;

TEST_CASE("a candidate") {
	const auto data = itgm_test::shared(cycle(6));
	const auto edge = Extender(data).single_edges().at(0);
	const auto scorer = std::make_shared<const Scorer>(data);
	const Candidate a(scorer, edge.graph, 1, edge.instances);
	const Candidate copy = a;
	CHECK(copy.same_as(a));
	CHECK_FALSE(a.same_as(Candidate(scorer, edge.graph, 1, edge.instances)));
	CHECK(a.size() == 1);
	CHECK(a.num_instances() == 6);
	CHECK(a.pattern_length() == scorer->pattern_length(*edge.graph));
	CHECK(a.mdl() == a.pattern_length() + a.selection().length);
	CHECK(a.bits_saved() == a.uncompressed() - copy.mdl());
	CHECK(&copy.selection() == &a.selection()); // worked out once for both

	const auto best =
	    scorer->select(*edge.graph, *edge.instances, compression::Method::exact);
	const Candidate given(scorer, edge.graph, 1, edge.instances, best);
	CHECK(given.optimal());
	CHECK(given.instances().size() == best.instances.size());
}

TEST_CASE("pruning by the graph does not score") {
	std::vector<Candidate> seen;
	Settings settings;
	settings.min_instances = 1;
	Hooks hooks;
	hooks.filter = [&](const Candidate& c) {
		seen.push_back(c);
		return c.size() == 0 ? Verdict::keep : Verdict::prune;
	};
	Miner miner(complete(5), settings, hooks);
	miner.step();
	miner.step();
	CHECK(miner.finished());
	REQUIRE(seen.size() == 2);
	CHECK(seen[0].scored());
	CHECK_FALSE(seen[1].scored());
	CHECK(seen[1].num_instances() == 10);
	CHECK(seen[1].mdl() > 0); // it can still be asked for
	CHECK(seen[1].scored());
}

TEST_CASE("importance, hiding and pruning") {
	Settings settings;
	settings.min_instances = 1;
	settings.max_size = 3;
	settings.extension_graph = true;
	Hooks hooks;
	hooks.importance = [](const Candidate& c) { return -c.graph()->num_vertices(); };
	const auto all = mine(complete(5), settings, hooks);
	// The vertex, the edge, then the triangle and the path, which ties by its score.
	CHECK(all.patterns.front().size == 0);
	CHECK(all.patterns.back().graph->num_vertices() == 4);
	CHECK(*all.patterns.back().importance == -4);

	hooks.filter = [](const Candidate& c) {
		return c.size() < 2 ? Verdict::hide : Verdict::keep;
	};
	const auto hidden = mine(complete(5), settings, hooks);
	CHECK(hidden.sizes == all.sizes);
	CHECK(hidden.patterns.front().size >= 2);
	CHECK(hidden.extension_graph->patterns.front().hidden);

	hooks.filter = [](const Candidate& c) {
		return c.size() < 2 ? Verdict::keep : Verdict::prune;
	};
	settings.max_size.reset();
	const auto pruned = mine(complete(5), settings, hooks);
	CHECK(pruned.largest_size == 2);
	CHECK(pruned.complete);
	CHECK(pruned.stopped ==
	      "no larger pattern has enough instances and passes the filter");

	hooks.importance = [](const Candidate&) { return std::nan(""); };
	CHECK(mining_error([&] { mine(complete(5), settings, hooks); }) ==
	      "the importance function must return a number, got nan");
	hooks.importance = [](const Candidate&) {
		return std::numeric_limits<double>::infinity();
	};
	CHECK(std::isinf(*mine(complete(5), settings, hooks).patterns[0].importance));
}

TEST_CASE("watching") {
	Settings settings;
	settings.max_size = 2;
	std::vector<std::string> events;
	Hooks hooks;
	hooks.watch = [&](const Status& s) {
		events.push_back(std::string(event_name(s.event)) + " " +
		                 std::to_string(s.size) + " " + std::to_string(s.found) + " " +
		                 std::to_string(s.extended) + "/" +
		                 std::to_string(s.to_extend));
		CHECK((s.pattern != nullptr) == (s.event == Event::pattern));
		CHECK(s.seconds >= 0);
		CHECK(static_cast<int>(s.sizes().size()) ==
		      s.size + (s.event == Event::size ? 1 : 0));
		CHECK(s.result().stopped == "the search was still going on");
		CHECK(s.best().size() == s.result().patterns.size());
	};
	const auto result = mine(cycle(8), settings, hooks);
	CHECK(result.stopped == "it reached max_size 2");
	CHECK(events == std::vector<std::string>{"pattern 0 1 0/0", "size 0 1 0/0",
	                                         "extended 1 0 1/1", "pattern 1 1 1/1",
	                                         "size 1 1 1/1", "pattern 2 1 0/1",
	                                         "extended 2 1 1/1", "size 2 1 1/1"});
}

TEST_CASE("stopping") {
	Settings settings;
	settings.max_size = 4;
	Hooks hooks;
	hooks.watch = [](const Status& s) {
		if (s.event == Event::pattern && s.size == 2) {
			s.stop("  that is\nenough ");
		}
	};
	const auto within = mine(cycle(12), settings, hooks);
	CHECK(within.largest_size == 1);
	CHECK_FALSE(within.complete);
	CHECK(within.stopped == "that is enough");

	hooks.watch = [](const Status& s) {
		if (s.event == Event::size && s.size == 2) {
			s.stop(" ");
		}
	};
	const auto after = mine(cycle(12), settings, hooks);
	CHECK(after.largest_size == 2);
	CHECK(after.stopped == "it was stopped");
	settings.max_size = 2; // stopped where it would have ended anyway
	CHECK(mine(cycle(12), settings, hooks).complete);
}

TEST_CASE("functions that throw, or that call the search") {
	Miner* self = nullptr;
	Hooks hooks;
	hooks.filter = [&](const Candidate& c) {
		CHECK(mining_error([&] { self->step(); }) ==
		      "the search is busy: a step has not returned yet");
		CHECK(mining_error([&] { self->count_next(); }) ==
		      "the search is busy: a step has not returned yet");
		if (c.size() == 2) {
			throw std::out_of_range("mine");
		}
		return Verdict::keep;
	};
	Miner miner(cycle(8), {}, hooks);
	self = &miner;
	miner.step();
	miner.step();
	const auto before = miner.sizes();
	CHECK_THROWS_AS(miner.step(), std::out_of_range);
	CHECK(miner.sizes() == before);
	CHECK(miner.result().largest_size == 1);
}

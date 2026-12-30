// Tests for cpp/src/itgm/mining/duplicates.cpp
#include <unordered_map>

#include "itgm/codes/canonical.hpp"
#include "itgm/mining/duplicates.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::shared;

TEST_CASE("names") {
	for (Duplicates d : duplicate_checks) {
		CHECK(duplicates_from_name(duplicates_name(d)) == d);
	}
	CHECK(itgm_test::mining_error([] { duplicates_from_name("x"); }) ==
	      "unknown duplicates 'x'; expected one of 'auto', 'canonical', "
	      "'isomorphism', 'smallest', 'lookup', 'backward'");
}

TEST_CASE("every check answers like canonical forms") {
	std::mt19937 rng(3);
	for (int tried = 0; tried < 80; ++tried) {
		const Graph data = itgm_test::random_graph(rng, 5, 6);
		CAPTURE(data.repr());
		const Extender x(shared(data));
		std::vector<std::unique_ptr<Parent>> level;
		for (const Found& f : x.single_edges()) {
			level.push_back(std::make_unique<Parent>(x, f.graph, f.instances,
			                                         edge_generators(*f.graph)));
		}
		for (int size = 2; size <= 4; ++size) {
			std::vector<std::unique_ptr<DuplicateCheck>> checks;
			for (Duplicates d : duplicate_checks) {
				checks.push_back(make_check(d));
			}
			// These graphs are small, so also switch between checks at small numbers.
			for (std::size_t many : {1U, 2U, 3U}) {
				checks.push_back(make_check(Duplicates::auto_, many));
			}
			std::unordered_map<Graph, int> forms;
			std::vector<std::unique_ptr<Parent>> next;
			for (const auto& parent : level) {
				for (const auto& check : checks) {
					check->start(*parent);
				}
				x.extensions(*parent, [&](const Extension& e) {
					const auto found = e.collect();
					const auto [it, fresh] =
					    forms.emplace(codes::canonical_graph(*e.graph()),
						              static_cast<int>(forms.size()));
					for (std::size_t i = 0; i < checks.size(); ++i) {
						CAPTURE(i);
						auto number = checks[i]->find(e);
						if (!number) {
							number = checks[i]->add(e, *found);
						}
						CHECK(*number == it->second);
						CHECK(checks[i]->count() == static_cast<int>(forms.size()));
					}
					// Also when only some of the patterns are extended.
					if (fresh && rng() % 2 == 0) {
						next.push_back(std::make_unique<Parent>(
						    x, e.graph(), found, e.lookup_generators(*found)));
					}
				});
			}
			level = std::move(next);
		}
	}
}

TEST_CASE("which checks need the instances of a duplicate") {
	const itgm_test::SingleEdge edge(itgm_test::cycle(5));
	const auto early = [&](Duplicates d, std::size_t many) {
		const auto check = make_check(d, many);
		std::optional<int> again;
		edge.x.extensions(edge.parent, [&](const Extension& path) {
			check->start(edge.parent);
			CHECK_FALSE(check->find(path));
			CHECK(check->add(path, *path.collect()) == 0);
			check->start(edge.parent);
			again = check->find(path);
			if (!again) {
				CHECK(check->add(path, *path.collect()) == 0);
			}
			CHECK(check->count() == 1);
		});
		return again == 0;
	};
	for (Duplicates d : duplicate_checks) {
		CHECK(early(d, 5) == (d != Duplicates::smallest));
	}
	// The path is reached in 10 steps.
	CHECK(early(Duplicates::auto_, 10));
	CHECK_FALSE(early(Duplicates::auto_, 11));
}

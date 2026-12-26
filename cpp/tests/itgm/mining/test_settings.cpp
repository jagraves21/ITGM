// Tests for cpp/src/itgm/mining/settings.cpp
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
	CHECK(mining_error([] { automorphisms_from_name("x"); }) ==
	      "unknown automorphisms 'x'; expected one of 'canonical', 'lookup'");
	CHECK(mining_error([] { save_instances_from_name("x"); }) ==
	      "unknown save_instances 'x'; expected one of 'none', 'chosen', 'all'");
}

TEST_CASE("numbers that are too small") {
	Settings s;
	CHECK(mining_error([&] { s.check(); }) == "no error");
	s.max_size = -1;
	CHECK(mining_error([&] { s.check(); }) == "max_size must be an int >= 0, got -1");
	s.min_instances = 0;
	CHECK(mining_error([&] { s.check(); }) ==
	      "min_instances must be an int >= 1, got 0");
	s.top_k = 0;
	CHECK(mining_error([&] { s.check(); }) == "top_k must be an int >= 1, got 0");
}

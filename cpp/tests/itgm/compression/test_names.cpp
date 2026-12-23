// Tests for cpp/src/itgm/compression/names.cpp
#include <doctest/doctest.h>

#include "itgm/compression/names.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;

TEST_CASE("names match the shared vectors") {
	const std::string alpha = "\xCE\xB1", beta = "\xCE\xB2", gamma = "\xCE\xB3";
	const std::string sigma = "\xCF\x83", tau = "\xCF\x84", omega = "\xCF\x89";
	LabelMaps thesis;
	thesis.set(Part::vertex, LabelMap({alpha, beta, gamma}));
	thesis.set(Part::undirected, LabelMap({omega}));
	thesis.set(Part::directed, LabelMap({sigma, tau, omega}));
	LabelMaps taken;
	taken.set(Part::vertex, LabelMap({"a", "b", "\xCE\x9B", "d"}));
	const std::map<std::string, LabelMaps> maps = {
	    {"7.4", thesis}, {"7.5", taken}, {"7.4 without instances", {}}};
	int checked = 0;
	const auto file = itgm_test::load_vectors("compression/examples.json");
	for (const auto& c : file.at("cases")) {
		const auto given = maps.find(c.at("name"));
		if (given == maps.end()) {
			continue;
		}
		const auto [d, h, instances] = itgm_test::case_of(c);
		for (Mode mode : modes) {
			CompressOptions options;
			options.mode = mode;
			const Compressed compressed = compress(d, h, instances, options);
			const LabelMaps names =
			    compressed_label_maps(compressed.scheme, given->second);
			for (Part part : parts) {
				const auto& expected =
				    c.at("modes").at(mode_name(mode)).at("names").at(part_name(part));
				const LabelMap* got = names.get(part);
				REQUIRE((got == nullptr) == expected.is_null());
				if (got) {
					CHECK(got->names() == expected.get<std::vector<std::string>>());
					++checked;
				}
			}
		}
	}
	CHECK(checked > 0);
}

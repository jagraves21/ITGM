// Tests for cpp/src/itgm/io/instances.cpp
#include <doctest/doctest.h>

#include <cstdio>

#include "itgm/io/instances.hpp"

#include "compression_support.hpp"

using namespace itgm;
using compression::Instance;

TEST_CASE("instance files match the shared vectors") {
	const auto file = itgm_test::load_vectors("io/cases.json").at("instances");
	const Graph data = itgm_test::graph_from(file.at("data"));
	const Graph pattern = itgm_test::graph_from(file.at("pattern"));
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		std::istringstream in(c.at("text").get<std::string>());
		CAPTURE(in.str());
		if (c.contains("error")) {
			CHECK_THROWS_WITH_AS(io::read_instances(in, data, pattern),
			                     c.at("error").get<std::string>().c_str(), FormatError);
		} else {
			CHECK(io::format_instances(io::read_instances(in, data, pattern)) ==
			      c.at("written").get<std::string>());
		}
	}
}

TEST_CASE("instance files of a collection match the shared vectors") {
	const auto file = itgm_test::load_vectors("io/cases.json").at("instances");
	const Graph graph = itgm_test::graph_from(file.at("data"));
	const Dataset data(std::vector<Graph>{graph, graph});
	const Graph pattern = itgm_test::graph_from(file.at("pattern"));
	REQUIRE_FALSE(file.at("collections").empty());
	for (const auto& c : file.at("collections")) {
		std::istringstream in(c.at("text").get<std::string>());
		CAPTURE(in.str());
		if (c.contains("error")) {
			CHECK_THROWS_WITH_AS(io::read_collection_instances(in, data, pattern),
			                     c.at("error").get<std::string>().c_str(), FormatError);
		} else {
			CHECK(io::format_collection_instances(io::read_collection_instances(
			          in, data, pattern)) == c.at("written").get<std::string>());
		}
	}
}

TEST_CASE("instance files of a collection round trip") {
	const auto [graph, pattern, instances] = itgm_test::thesis_case();
	const Dataset data(std::vector<Graph>{graph, graph, graph});
	const std::vector<std::vector<Instance>> lists = {{}, instances, {instances[0]}};
	const std::string path = "itgm_test_collection.instances";
	io::write_collection_instances(lists, path);
	CHECK(io::read_collection_instances(path, data, pattern) == lists);
	std::remove(path.c_str());
	std::stringstream text;
	io::write_collection_instances(lists, text);
	CHECK(text.str() == io::format_collection_instances(lists));
	CHECK(io::read_collection_instances(text, data, pattern) == lists);
}

TEST_CASE("instance files round trip") {
	const auto [data, pattern, instances] = itgm_test::thesis_case();
	const std::string path = "itgm_test_instances.instances";
	io::write_instances(instances, path);
	CHECK(io::read_instances(path, data, pattern) == instances);
	std::remove(path.c_str());
	std::stringstream text;
	io::write_instances(instances, text);
	CHECK(text.str() == io::format_instances(instances));
	CHECK(io::read_instances(text, data, pattern) == instances);
	CHECK_THROWS_AS(io::read_instances("no/such.instances", data, pattern), FileError);
}

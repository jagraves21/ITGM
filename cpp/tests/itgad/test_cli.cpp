// Tests for cpp/tools/itgad/cli.cpp
#include <doctest/doctest.h>

#include <filesystem>
#include <sstream>
#include <string>
#include <vector>

#include "cli/cli.hpp"
#include "folder_support.hpp"
#include "itgad/cli.hpp"

TEST_CASE("the command lines in the shared vectors give Python's output") {
	const itgm_test::TempFolder folder("itgad-cli");
	const auto data = itgm_test::load_vectors("itgad/cli.json");
	std::filesystem::current_path(folder / "");
	for (const auto& item : data.at("files").items()) {
		itgm_test::write_file(item.key(), item.value());
	}
	REQUIRE_FALSE(data.at("steps").empty());
	for (const auto& step : data.at("steps")) {
		const std::vector<std::string> args = step.at("args");
		CAPTURE(step.at("args").dump());
		std::istringstream in(step.at("stdin").get<std::string>());
		std::ostringstream out, err;
		const bool mine = step.at("tool") == "itgm";
		const int status = mine ? itgm::cli::main(args, in, out, err)
		                        : itgad::cli::main(args, in, out, err);
		CHECK(status == step.at("status").get<int>());
		if (step.contains("stdout")) {
			CHECK(out.str() == step.at("stdout").get<std::string>());
			CHECK(err.str() == step.at("stderr").get<std::string>());
		}
	}
	std::filesystem::current_path(ITGM_REPO_ROOT);
}

TEST_CASE("the help says whose method it is") {
	std::istringstream in;
	std::ostringstream out, err;
	CHECK(itgad::cli::main({"--help"}, in, out, err) == 0);
	CHECK(out.str().find("William Eberle and Lawrence\nHolder") != std::string::npos);
	CHECK(out.str().find("--cost KIND=X") != std::string::npos);
}

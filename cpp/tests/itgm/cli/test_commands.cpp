// Tests for cpp/tools/cli/commands.cpp
#include <doctest/doctest.h>

#include <sstream>
#include <string>
#include <vector>

#include "cli/cli.hpp"
#include "support.hpp"

#if defined(_WIN32)
#include <direct.h>
#define itgm_chdir _chdir
#else
#include <unistd.h>
#define itgm_chdir chdir
#endif

namespace {

struct Result {
	int status;
	std::string out, err;
};

Result run(const std::vector<std::string>& args, const std::string& stdin_text = "") {
	std::istringstream in(stdin_text);
	std::ostringstream out, err;
	int status = itgm::cli::main(args, in, out, err);
	return {status, out.str(), err.str()};
}

} // namespace

TEST_CASE("the command lines in the shared vectors give Python's output") {
	REQUIRE(itgm_chdir(ITGM_REPO_ROOT) == 0);
	const auto data = itgm_test::load_vectors("cli/cases.json");
	REQUIRE_FALSE(data.at("cases").empty());
	for (const auto& c : data.at("cases")) {
		const std::vector<std::string> args = c.at("args");
		CAPTURE(c.at("args").dump());
		Result r = run(args, c.at("stdin"));
		CHECK(r.status == c.at("status").get<int>());
		if (c.contains("stdout")) {
			CHECK(r.out == c.at("stdout").get<std::string>());
			CHECK(r.err == c.at("stderr").get<std::string>());
		}
	}
}

TEST_CASE("command names") {
	CHECK(itgm::cli::command_names() ==
	      std::vector<std::string>{"convert", "info", "encode", "length", "decode"});
}

TEST_CASE("each itgm-<command> runs its command") {
	REQUIRE(itgm_chdir(ITGM_REPO_ROOT) == 0);
	const std::string file = "docs/examples/directed-graph/directed-graph.itgm";
	for (const std::string& name : itgm::cli::command_names()) {
		std::istringstream in1, in2;
		std::ostringstream out1, err1, out2, err2;
		std::vector<std::string> args{file};
		if (name == "decode") {
			args = {"--help"};
		}
		std::vector<std::string> full{name};
		full.insert(full.end(), args.begin(), args.end());
		int a = itgm::cli::command_main(name, args, in1, out1, err1);
		int b = itgm::cli::main(full, in2, out2, err2);
		CAPTURE(name);
		CHECK(a == b);
		if (name != "decode") {
			CHECK(out1.str() == out2.str());
		}
	}
}

TEST_CASE("bad command lines exit with status 2") {
	CHECK(run({}).status == 2);
	CHECK(run({"frobnicate"}).status == 2);
	CHECK(run({"info", "--no-such-option", "x.itgm"}).status == 2);
	Result r = run({"--version"});
	CHECK(r.status == 0);
	CHECK(r.out.find("itgm ") == 0);
}

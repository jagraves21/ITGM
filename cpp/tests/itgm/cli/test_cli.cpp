// Tests for cpp/tools/cli/cli.cpp and the commands
#include <doctest/doctest.h>

#include <cstdio>
#include <fstream>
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
	      std::vector<std::string>{"convert", "info", "encode", "length", "decode",
	                               "score", "compress", "decompress", "instances"});
}

TEST_CASE("each itgm-<command> runs its command") {
	REQUIRE(itgm_chdir(ITGM_REPO_ROOT) == 0);
	const std::string file = "docs/examples/directed-graph/directed-graph.itgm";
	for (const std::string& name : itgm::cli::command_names()) {
		std::istringstream in1, in2;
		std::ostringstream out1, err1, out2, err2;
		std::vector<std::string> args{file};
		if (name == "score" || name == "compress" || name == "instances") {
			args.push_back(file);
		} else if (name == "decode" || name == "decompress") {
			args = {"--help"};
		}
		std::vector<std::string> full{name};
		full.insert(full.end(), args.begin(), args.end());
		int a = itgm::cli::command_main(name, args, in1, out1, err1);
		int b = itgm::cli::main(full, in2, out2, err2);
		CAPTURE(name);
		CHECK(a == b);
		if (args[0] != "--help") {
			CHECK(out1.str() == out2.str());
		}
	}
}

TEST_CASE("compress saves the graph and the instances") {
	REQUIRE(itgm_chdir(ITGM_REPO_ROOT) == 0);
	const std::string data = "docs/examples/compression-data/compression-data.itgm";
	const std::string pattern =
	    "docs/examples/compression-pattern/compression-pattern.itgm";
	const std::string base = std::string(ITGM_TEST_OUTPUT_DIR) + "/compress_test";
	const auto text = [&](const std::string& extension) {
		std::ifstream in(base + extension, std::ios::binary);
		REQUIRE(in.good());
		std::ostringstream buf;
		buf << in.rdbuf();
		return buf.str();
	};
	const std::vector<std::string> args = {
	    "compress",         data,           pattern,        "--mode",
	    "non-collapsing",   "--save-graph", base + ".itgm", "--save-instances",
	    base + ".instances"};
	const Result r = run(args);
	CHECK(r.status == 0);
	CHECK(r.err.empty());
	CHECK(text(".instances") ==
	      "itgm instances 1\ni 0 1 2 3 : 1 2 3 4\ni 7 8 9 10 : 10 11 12 13\n");
	CHECK(text(".itgm").find("graph 5\n") != std::string::npos);
	CHECK(text(".labels").find("3 \xCE\x9B\n") != std::string::npos);
	// The saved instances give the same score as choosing them again.
	const Result again =
	    run({"score", data, pattern, "--instances", base + ".instances", "--no-select",
		     "--mode", "non-collapsing"});
	CHECK(again.out.find("instances  2 of 2 (all)\n") == 0);
	CHECK(again.out.find("L(D|H)     72\n") != std::string::npos);

	// GraphML is only in the Python tools; no codeword is printed first.
	const Result bad = run({"compress", data, pattern, "--save-graph", "x.graphml"});
	CHECK(bad.status == 1);
	CHECK(bad.out.empty());
	CHECK(bad.err.find("GraphML and GML need networkx") != std::string::npos);
	for (const char* extension : {".itgm", ".labels", ".instances"}) {
		std::remove((base + extension).c_str());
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

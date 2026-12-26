// Tests for cpp/tools/cli/cli.cpp and the commands
#include <doctest/doctest.h>

#include <csignal>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "cli/cli.hpp"
#include "folder_support.hpp"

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

bool little_endian() {
	return itgm::mining::machine_order() == itgm::mining::ByteOrder::little;
}

// The bytes of a file in mining/folders.json: hexadecimal digits for .bin, otherwise
// the lines.
std::string file_from(const std::string& name, const std::vector<std::string>& lines) {
	const bool binary = name.size() > 4 && name.substr(name.size() - 4) == ".bin";
	std::string text;
	for (std::size_t i = 0; i < lines.size(); ++i) {
		text += (i == 0 || binary ? "" : "\n") + lines[i];
	}
	if (!binary) {
		return text;
	}
	std::string out;
	for (std::size_t i = 0; i < text.size(); i += 2) {
		out += static_cast<char>(std::stoi(text.substr(i, 2), nullptr, 16));
	}
	return out;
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

TEST_CASE("results folders have Python's bytes, and the commands its output") {
	const itgm_test::TempFolder folder("cli");
	const auto data = itgm_test::load_vectors("mining/folders.json");
	REQUIRE_FALSE(data.at("cases").empty());
	int number = 0;
	for (const auto& c : data.at("cases")) {
		const auto at = folder / std::to_string(++number);
		std::filesystem::create_directories(at);
		std::filesystem::current_path(at);
		for (const auto& item : c.at("data").items()) {
			itgm_test::write_file(item.key(), item.value());
		}
		for (const auto& step : c.at("steps")) {
			CAPTURE(number);
			CAPTURE(step.at("args").dump());
			const Result r = run(step.at("args"));
			CHECK(r.status == step.at("status").get<int>());
			CHECK(r.out == step.at("stdout").get<std::string>());
			CHECK(r.err == step.at("stderr").get<std::string>());
			if (!step.contains("files") || !little_endian()) {
				continue;
			}
			std::map<std::string, std::string> expected;
			for (const auto& item : step.at("files").items()) {
				expected[item.key()] = file_from(item.key(), item.value());
			}
			CHECK(itgm_test::contents("run") == expected);
		}
	}
	std::filesystem::current_path(ITGM_REPO_ROOT);
}

TEST_CASE("results export writes files for the other commands") {
	const itgm_test::TempFolder folder("export");
	const std::string data =
	    itgm_test::repo_path("docs/examples/compression-data/compression-data.itgm");
	std::filesystem::current_path(folder / "");
	REQUIRE(run({"mine", data, "-o", "run", "--save-instances", "all"}).status == 0);
	Result r = run({"results", "export", "run", "15"});
	CHECK(r.out == "pattern-15.itgm\npattern-15.instances\npattern-15.labels\n");
	r = run(
	    {"results", "export", "./run/", "15", "--instances", "chosen", "-o", "./best"});
	CHECK(r.out == "best.itgm\nbest.instances\nbest.labels\n");
	r = run({"score", data, "best.itgm", "--instances", "best.instances"});
	CHECK(r.out.find("total      134") != std::string::npos);
	std::filesystem::current_path(ITGM_REPO_ROOT);
}

TEST_CASE("importances and hidden patterns are listed") {
	using namespace itgm::mining;
	const itgm_test::TempFolder folder("importance");
	Hooks hooks;
	hooks.importance = [](const Candidate& c) { return c.size() + 0.5; };
	hooks.filter = [](const Candidate& c) {
		return c.size() == 0 ? Verdict::hide : Verdict::keep;
	};
	Settings s;
	s.max_size = 1;
	s.extension_graph = true;
	const std::string path = (folder / "run").string();
	mine(itgm_test::folder_data(), s, hooks, path);
	const Result r = run({"results", "list", path});
	CHECK(r.out.find("importance  hidden\n") != std::string::npos);
	const auto first = r.out.find("1.5         no\n");
	const auto last = r.out.find("0.5         yes\n");
	CHECK(first != std::string::npos);
	CHECK(last != std::string::npos);
	CHECK(first < last);
	CHECK(run({"results", "info", path}).out.find("importance") != std::string::npos);
	Miner(itgm_test::folder_data(), s, hooks, folder / "part").step();
	CHECK(run({"mine", "--resume", (folder / "part").string()})
	          .err.find("has a function for importance") != std::string::npos);
	mine(itgm_test::folder_data(), s, {}, folder / "plain");
	CHECK(run({"results", "list", (folder / "plain").string(), "--sort", "importance"})
	          .err == "itgm results: error: the search had no importance function to "
	                  "sort by\n");
}

TEST_CASE("Ctrl-C ends a search with a message") {
	const itgm_test::TempFolder folder("interrupt");
	const itgm_test::HookGuard guard;
	const std::string data =
	    itgm_test::repo_path("docs/examples/compression-data/compression-data.itgm");
	const std::string path = (folder / "run").make_preferred().string();
	int changes = 0;
	itgm::detail::file_hooks().before_change = [&](const std::filesystem::path&) {
		if (++changes == 60) {
			std::raise(SIGINT);
		}
	};
	const Result r =
	    run({"mine", data, "-o", path, "--extension-graph", "--min-instances", "1"});
	CHECK(r.status == 1);
	CHECK(r.out.empty());
	CHECK(r.err == "itgm mine: error: interrupted; go on with --resume " + path + "\n");
	itgm::detail::file_hooks() = {};
	CHECK(run({"mine", "--resume", path}).status == 0);
}

TEST_CASE("command names") {
	CHECK(itgm::cli::command_names() ==
	      std::vector<std::string>{"convert", "info", "encode", "length", "decode",
	                               "score", "compress", "decompress", "instances",
	                               "mine", "results"});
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
		} else if (name == "decode" || name == "decompress" || name == "results") {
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
	const Result action = run({"results", "print"});
	CHECK(action.status == 2);
	CHECK(action.err ==
	      "usage: itgm results [-h] ACTION ...\nitgm results: error: argument ACTION: "
	      "invalid choice: 'print' (choose from 'info', 'list', 'show', 'export', "
	      "'combine', 'check')\n");
	CHECK(run({"results", "--help"}).out.find("    show                Print one") !=
	      std::string::npos);
	CHECK(run({"results", "show", "--help"}).out.find("usage: itgm results show") == 0);
	Result r = run({"--version"});
	CHECK(r.status == 0);
	CHECK(r.out.find("itgm ") == 0);
}

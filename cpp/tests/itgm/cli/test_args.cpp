// Tests for cpp/tools/cli/args.cpp
#include <doctest/doctest.h>

#include <sstream>
#include <string>

#include "cli/args.hpp"

using namespace itgm::cli;

namespace {

Parser make() {
	Parser p("prog", "A test parser.");
	p.add(Positional{"files", "FILE", "input files", true});
	Option output;
	output.names = {"-o", "--output"};
	output.dest = "output";
	output.help = "output file";
	p.add(output);
	Option format;
	format.names = {"--format"};
	format.dest = "format";
	format.choices = {"a", "b"};
	format.default_value = "a";
	p.add(format);
	for (const char* name : {"verbose", "left", "right"}) {
		Option flag;
		flag.names = {std::string("--") + name};
		flag.dest = name;
		flag.flag = true;
		p.add(flag);
	}
	Option version;
	version.names = {"--version-x"};
	version.dest = "version_x";
	p.add(version);
	p.exclusive("left", "right");
	return p;
}

Args parse(const std::vector<std::string>& args) {
	std::ostringstream out;
	return make().parse(args, out);
}

std::string error(const std::vector<std::string>& args) {
	try {
		parse(args);
	} catch (const UsageError& e) {
		return e.what();
	}
	return "no error";
}

} // namespace

TEST_CASE("options, flags and positionals") {
	Args a = parse({"x.itgm", "--out", "y", "--verbose", "z.itgm"});
	CHECK(a.list("files") == std::vector<std::string>{"x.itgm", "z.itgm"});
	CHECK(a.get("output") == "y");
	CHECK(a.flag("verbose"));
	CHECK_FALSE(a.flag("left"));
	CHECK(a.get("format") == "a");
	CHECK_FALSE(a.get("version_x").has_value());
}

TEST_CASE("values that look like options") {
	Args a = parse({"--output=-3", "--", "--x"});
	CHECK(a.get("output") == "-3");
	CHECK(a.list("files") == std::vector<std::string>{"--x"});
	CHECK(parse({"-o", "-5"}).get("output") == "-5");
	CHECK(parse({"--format", "b"}).get("format") == "b");
}

TEST_CASE("command-line errors read like argparse's") {
	CHECK(error({"--ver"}) ==
	      "ambiguous option: --ver could match --verbose, --version-x");
	CHECK(error({"--format", "c"}).find("argument --format: invalid choice: 'c'") == 0);
	CHECK(error({"-o"}) == "argument -o/--output: expected one argument");
	CHECK(error({"--nope"}) == "unrecognized arguments: --nope");
	CHECK(error({"--left", "--right"}) ==
	      "argument --right: not allowed with argument --left");
}

TEST_CASE("--help prints the usage and stops") {
	std::ostringstream out;
	CHECK_THROWS_AS(make().parse({"--help"}, out), EarlyExit);
	CHECK(out.str().find("usage: prog") == 0);
	CHECK(out.str().find("A test parser.") != std::string::npos);
	CHECK(out.str().find("--output") != std::string::npos);
}

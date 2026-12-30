// A small command-line parser that accepts what the Python tools' argparse
// parsers accept: long options with a separate or "=" value, unique prefixes of
// long options, flags, choices, positionals, "--", and -h/--help.
#pragma once

#include <functional>
#include <map>
#include <optional>
#include <ostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace itgm::cli {

// A command-line error: printed after the usage line, with exit status 2.
class UsageError : public std::runtime_error {
public:
	using std::runtime_error::runtime_error;
};

// Thrown by --help and --version after printing; the exit status is 0.
struct EarlyExit {};

struct Option {
	std::vector<std::string> names; // such as {"-o", "--output"}
	std::string dest;
	bool flag = false; // takes no value
	std::vector<std::string> choices;
	std::string metavar;
	std::string help;
	std::optional<std::string> default_value;
	bool required = false;
	std::string group;
	// Checks and normalizes a value; throws UsageError with the message argparse
	// would give after "argument --name: ".
	std::function<std::string(const std::string&)> check;
	bool repeat = false; // can be given more than once: its values go into a list
};

struct Positional {
	std::string dest;
	std::string metavar;
	std::string help;
	bool many = false;     // nargs="*"
	bool optional = false; // nargs="?"
	// As for an Option, unless there are many.
	std::function<std::string(const std::string&)> check = {};
};

class Args {
public:
	bool flag(const std::string& dest) const;
	std::optional<std::string> get(const std::string& dest) const;
	// The values of a positional with many or of an option that repeats. Empty if there
	// are none.
	const std::vector<std::string>& list(const std::string& dest) const;

	std::map<std::string, bool> flags;
	std::map<std::string, std::string> values;
	std::map<std::string, std::vector<std::string>> lists;
};

class Parser {
public:
	Parser(std::string prog, std::string description)
	    : prog_(std::move(prog)), description_(std::move(description)) {}

	const std::string& prog() const {
		return prog_;
	}
	const std::vector<Option>& options() const {
		return options_;
	}
	void add(Option option);
	void add(Positional positional);
	// The first option of each pair may not be given with the second.
	void exclusive(const std::string& a, const std::string& b);
	// Describes an option group in --help.
	void describe_group(const std::string& group, const std::string& text);

	// Parses args; prints help to out for -h. Throws UsageError or EarlyExit.
	Args parse(const std::vector<std::string>& args, std::ostream& out) const;

	std::string usage() const;
	std::string help() const;

private:
	const Option* find_long(const std::string& name) const;

	std::string prog_;
	std::string description_;
	std::vector<Option> options_;
	std::vector<Positional> positionals_;
	std::vector<std::pair<std::string, std::string>> exclusive_;
	std::vector<std::pair<std::string, std::string>> groups_;
};

} // namespace itgm::cli

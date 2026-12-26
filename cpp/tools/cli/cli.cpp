#include "cli/cli.hpp"

#include <istream>
#include <ostream>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/version.hpp"

#include "cli/args.hpp"
#include "cli/command.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

using detail::py_repr;

Option opt(std::vector<std::string> names, std::string dest, bool flag) {
	Option o;
	o.names = std::move(names);
	o.dest = std::move(dest);
	o.flag = flag;
	return o;
}

namespace {

const std::vector<Command>& commands() {
	static const std::vector<Command> all = {
	    convert_command(),   info_command(),  encode_command(),   length_command(),
	    decode_command(),    score_command(), compress_command(), decompress_command(),
	    instances_command(), mine_command(),  results_command(),
	};
	return all;
}

const Command* find_command(const std::vector<Command>& among,
                            const std::string& name) {
	for (const auto& c : among) {
		if (c.name == name) {
			return &c;
		}
	}
	return nullptr;
}

// The one of several commands that args start with, as argparse finds a subcommand.
// what is "COMMAND" or "ACTION". Throws UsageError if there is none.
const Command* chosen_command(const std::vector<Command>& among,
                              const std::vector<std::string>& args,
                              const std::string& what) {
	if (args.empty() || (args[0].size() > 1 && args[0][0] == '-')) {
		throw UsageError("the following arguments are required: " + what);
	}
	if (const Command* found = find_command(among, args[0])) {
		return found;
	}
	std::vector<std::string> quoted;
	for (const auto& c : among) {
		quoted.push_back(py_repr(c.name));
	}
	throw UsageError("argument " + what + ": invalid choice: " + py_repr(args[0]) +
	                 " (choose from " + detail::join(quoted, ", ") + ")");
}

// The --help of a tool with several commands.
std::string commands_help(const std::string& usage, const std::string& description,
                          const std::vector<Command>& among, const std::string& what) {
	std::string out =
	    usage + "\n" + description + "\n\npositional arguments:\n  " + what + "\n";
	for (const auto& c : among) {
		out += "    " + pad(c.name, 20) +
		       c.description.substr(0, c.description.find('\n')) + "\n";
	}
	return out +
	       "\noptions:\n  -h, --help            show this help message and exit\n";
}

int bad_usage(Streams& s, const std::string& usage, const std::string& prog,
              const std::string& message) {
	s.err << usage << prog << ": error: " << message << "\n";
	return 2;
}

// Runs a command. Errors in the input are told under the name shown.
int execute(const Command& c, const std::string& prog, const std::string& shown,
            const std::vector<std::string>& args, Streams& s) {
	if (!c.actions.empty()) {
		const std::string usage = "usage: " + prog + " [-h] ACTION ...\n";
		if (!args.empty() && (args[0] == "-h" || args[0] == "--help")) {
			s.out << commands_help(usage, rstrip(c.description), c.actions, "ACTION");
			return 0;
		}
		try {
			const Command* action = chosen_command(c.actions, args, "ACTION");
			return execute(*action, prog + " " + action->name, shown,
			               {args.begin() + 1, args.end()}, s);
		} catch (const UsageError& exc) {
			return bad_usage(s, usage, prog, exc.what());
		}
	}
	s.prog = shown;
	Parser parser(prog, c.description);
	c.configure(parser);
	Args parsed;
	try {
		parsed = parser.parse(args, s.out);
	} catch (const EarlyExit&) {
		return 0;
	} catch (const UsageError& exc) {
		return bad_usage(s, parser.usage(), prog, exc.what());
	}
	try {
		return c.run(parsed, s);
	} catch (const FileError& exc) {
		s.err << shown << ": error: " << exc.filename() << ": " << exc.what() << "\n";
	} catch (const std::exception& exc) {
		s.err << shown << ": error: " << exc.what() << "\n";
	}
	return 1;
}

} // namespace

const std::vector<std::string>& command_names() {
	static const std::vector<std::string> names = [] {
		std::vector<std::string> out;
		for (const auto& c : commands()) {
			out.push_back(c.name);
		}
		return out;
	}();
	return names;
}

int main(const std::vector<std::string>& args, std::istream& in, std::ostream& out,
         std::ostream& err) {
	Streams s{in, out, err};
	const std::string usage = "usage: itgm [-h] [--version] COMMAND ...\n";
	if (!args.empty() && (args[0] == "-h" || args[0] == "--help")) {
		out << commands_help(
		           usage, "Information-Theoretic Graph Mining: graph codes and tools.",
		           commands(), "COMMAND")
		    << "  --version             show program's version number and exit\n";
		return 0;
	}
	if (!args.empty() && args[0] == "--version") {
		out << "itgm " << itgm::version() << "\n";
		return 0;
	}
	try {
		const Command* c = chosen_command(commands(), args, "COMMAND");
		const std::string prog = "itgm " + c->name;
		return execute(*c, prog, prog, {args.begin() + 1, args.end()}, s);
	} catch (const UsageError& exc) {
		return bad_usage(s, usage, "itgm", exc.what());
	}
}

int command_main(const std::string& name, const std::vector<std::string>& args,
                 std::istream& in, std::ostream& out, std::ostream& err) {
	Streams s{in, out, err};
	const Command* c = find_command(commands(), name);
	if (c == nullptr) {
		throw GraphError("unknown command " + name);
	}
	return execute(*c, "itgm-" + name, "itgm-" + name, args, s);
}

} // namespace itgm::cli

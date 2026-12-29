#include "cli/codewords.hpp"

#include <fstream>
#include <istream>
#include <iterator>
#include <utility>
#include <vector>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/label_maps.hpp"

#include "cli/formats.hpp"

namespace itgm::cli {

using detail::py_repr;

namespace {

std::vector<std::string> split_lines(const std::string& text) {
	std::vector<std::string> lines;
	std::size_t start = 0;
	while (start < text.size()) {
		auto nl = text.find('\n', start);
		std::string line =
		    text.substr(start, nl == std::string::npos ? nl : nl - start);
		if (!line.empty() && line.back() == '\r') {
			line.pop_back();
		}
		lines.push_back(line);
		if (nl == std::string::npos) {
			break;
		}
		start = nl + 1;
	}
	return lines;
}

std::string read_all(std::istream& in) {
	return std::string(std::istreambuf_iterator<char>(in), {});
}

std::vector<std::string> read_codewords(const Args& args, Streams& s) {
	const auto& given = args.list("codewords");
	const auto input = args.get("input");
	if (!given.empty() && input) {
		throw CodeError("give codewords as arguments or with --input, not both");
	}
	std::vector<std::string> lines;
	if (!given.empty()) {
		lines = given;
	} else if (!input || *input == stdio) {
		lines = split_lines(read_all(s.in));
	} else {
		std::ifstream f(*input, std::ios::binary);
		if (!f) {
			throw FileError(*input, "No such file or directory");
		}
		lines = split_lines(read_all(f));
	}
	std::vector<std::string> words;
	for (const auto& line : lines) {
		std::string word;
		for (char c : line) {
			if (!detail::is_space(c)) {
				word += c;
			}
		}
		if (word.empty() || word[0] == '#') {
			continue;
		}
		if (word.find_first_not_of("01") != std::string::npos) {
			throw CodeError("a codeword may hold only 0s and 1s, got " +
			                py_repr(detail::strip(line)));
		}
		words.push_back(word);
	}
	if (words.empty()) {
		throw CodeError("no codewords to decode");
	}
	return words;
}

} // namespace

void add_codeword_options(Parser& p) {
	p.add(Positional{"codewords", "CODEWORD", "codewords to decode", true});
	const std::string g = "input and output";
	Option input = opt({"--input"}, "input");
	input.metavar = "FILE";
	input.help = "read codewords from FILE, one per line (- for stdin)";
	input.group = g;
	p.add(input);
	Option output = opt({"-o", "--output"}, "output");
	output.metavar = "FILE";
	output.default_value = stdio;
	output.help = "save the graphs to FILE (default: print them as .itgm)";
	output.group = g;
	p.add(output);
	Option to = opt({"--to"}, "to_format");
	to.choices = format_names(true);
	to.help = "output format (default: from the extension; itgm for stdout)";
	to.group = g;
	p.add(to);
	Option labels = opt({"--labels"}, "labels");
	labels.metavar = "FILE";
	labels.help = "a .labels file whose names the decoded graphs get";
	labels.group = g;
	p.add(labels);
	Option out_labels = opt({"--out-labels"}, "out_labels");
	out_labels.metavar = "FILE";
	out_labels.help = "where an itgm output's label names go (default: the .labels "
	                  "file beside it, when there are names)";
	out_labels.group = g;
	p.add(out_labels);
}

void decode_all(const Args& args, Streams& s,
                const std::function<std::vector<Graph>(const std::string&)>& decode) {
	const std::string output = *args.get("output");
	const Format fmt = detect(output, args.get("to_format"), true);
	const auto words = read_codewords(args, s);
	std::vector<Graph> graphs;
	for (std::size_t n = 0; n < words.size(); ++n) {
		const std::string where =
		    words.size() > 1 ? "codeword " + std::to_string(n) + ": " : "";
		try {
			for (Graph& g : decode(words[n])) {
				graphs.push_back(std::move(g));
			}
		} catch (const DecodeError& exc) {
			throw DecodeError(where + exc.what());
		} catch (const CompressionError& exc) {
			throw CompressionError(where + exc.what());
		}
	}
	const auto labels = args.get("labels");
	const LabelMaps maps = labels ? io::read_label_maps(*labels) : LabelMaps();
	const Dataset data =
	    graphs.size() == 1 ? Dataset(graphs.front(), maps) : Dataset(graphs, maps);
	write_output(data, output, fmt, args.get("out_labels"), s);
}

} // namespace itgm::cli

#include <ostream>

#include "itgm/detail/text.hpp"

#include "cli/command.hpp"
#include "cli/formats.hpp"
#include "cli/options.hpp"

namespace itgm::cli {

namespace {

void configure(Parser& p) {
	add_input_options(p);
}

int run(const Args& args, Streams& s) {
	const Dataset data = read_input(args, s);
	std::size_t directed = 0;
	std::size_t total = 0;
	std::size_t vertices = 0;
	for (const Graph& g : data) {
		directed += g.directed_edges().size();
		total += g.num_edges();
		vertices += static_cast<std::size_t>(g.num_vertices());
	}
	const Alphabets& a = data.alphabets();
	const auto flags = type_flags(data.minimal_type());
	const std::vector<std::pair<std::string, std::string>> rows = {
	    {"graphs", std::to_string(data.size())},
	    {"vertices", std::to_string(vertices)},
	    {"edges", std::to_string(total - directed) + " undirected, " +
		              std::to_string(directed) + " directed"},
	    {"alphabets", std::to_string(a.vertex()) + "," +
		                  std::to_string(a.undirected()) + "," +
		                  std::to_string(a.directed())},
	    {"type", flags.empty() ? "simple (no flags)" : detail::join(flags, " ")},
	};
	for (const auto& [key, value] : rows) {
		s.out << pad(key, 10) << " " << value << "\n";
	}
	return 0;
}

} // namespace

Command info_command() {
	return {"info",
	        "Print a graph file's size, alphabets and minimal type.\n\n"
	        "The type line gives the flags that select the minimal type in encode, "
	        "length\n"
	        "and decode; the alphabets line gives the value for --alphabets.\n",
	        configure, run};
}

} // namespace itgm::cli

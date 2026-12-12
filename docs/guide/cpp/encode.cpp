// Reads the example graph "graph", encodes it, and prints the codeword, its
// parts and its lengths.
#include <iomanip>
#include <iostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/io/native.hpp"

int main() {
	const itgm::Graph g = itgm::io::read_graph("docs/examples/graph/graph.itgm");
	const itgm::codes::GraphCode code(g.minimal_type(), g.alphabets());
	const itgm::codes::Bits bits = code.encode(g);
	std::cout << bits.str() << " (" << bits.size() << " bits)\n";
	for (const auto& [name, part] : code.parts(g)) {
		std::cout << name << " " << part.str() << "\n";
	}
	std::cout << code.length(g) << " " << std::fixed << std::setprecision(3)
	          << code.theoretical_length(g) << "\n";
}

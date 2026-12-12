// Decodes a codeword of the simple-graph code, and handles a bad codeword.
#include <iostream>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/native.hpp"

int main() {
	using namespace itgm;
	const Graph g = io::read_graph("docs/examples/graph/graph.itgm");
	const codes::GraphCode code(g.minimal_type(), g.alphabets());

	const Graph decoded = code.decode("0111001110011100100001000010110110111101");
	std::cout << decoded.repr() << "\n";
	std::cout << std::boolalpha << codes::is_isomorphic(decoded, g) << "\n";

	try {
		code.decode("01110011100");
	} catch (const DecodeError& e) {
		std::cout << "DecodeError: " << e.what() << "\n";
	}
}

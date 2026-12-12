// Encodes the example graph "graph" with Elias gamma, and as a more general type.
#include <iostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/io/native.hpp"

int main() {
	using namespace itgm;
	using namespace itgm::codes;
	const Graph g = io::read_graph("docs/examples/graph/graph.itgm");

	CodeConfig config;
	config.integer_code = IntegerCode::gamma;
	std::cout << GraphCode(g.minimal_type(), g.alphabets(), config).encode(g).str()
	          << "\n";

	GraphType t;
	t.directedness = Directedness::mixed;
	t.vertex_labeling = Labeling::multi;
	const Graph gt = g.as_type(t);
	std::cout << GraphCode(t, gt.alphabets()).length(gt) << " "
	          << view_offset(g.minimal_type(), t) << "\n";
}

// Builds a small labeled graph and prints its minimal type and codeword.
#include <iostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/graphs/builder.hpp"

int main() {
	itgm::GraphBuilder b;
	const int c = b.add_vertex({0});
	const int h1 = b.add_vertex({1});
	const int h2 = b.add_vertex({1});
	b.add_edge({c, h1});
	b.add_edge({c, h2});
	const itgm::Graph mol = b.build();
	std::cout << mol.num_vertices() << " vertices, " << mol.num_edges() << " edges\n";

	itgm::GraphType t;
	t.vertex_labeling = itgm::Labeling::single;
	std::cout << std::boolalpha << (mol.minimal_type() == t) << "\n";
	std::cout << itgm::codes::encode(mol).str() << "\n";
}

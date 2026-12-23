// Finds a pattern's instances, chooses the ones to compress by, prints the MDL
// score, and sends the data graph as a codeword and back.
#include <iostream>
#include <string>
#include <vector>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/codeword.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/io/native.hpp"

int main() {
	using namespace itgm;
	using namespace itgm::compression;
	const std::string folder = "docs/examples/compression-";
	const Graph data = io::read_graph(folder + "data/compression-data.itgm");
	const Graph pattern = io::read_graph(folder + "pattern/compression-pattern.itgm");

	const std::vector<Instance> found = find_instances(data, pattern);
	const Selection chosen = select_instances(data, pattern, found);
	std::cout << found.size() << " instances, " << chosen.instances.size()
	          << " chosen\n";

	for (Mode mode : modes) {
		LengthOptions options;
		options.mode = mode;
		const Score score = mdl_score(data, pattern, chosen.instances, options);
		std::cout << mode_name(mode) << " " << score.pattern << " + " << score.data
		          << " bits, not " << score.uncompressed << "\n";
	}

	const Compressed c = compress(data, pattern, chosen.instances);
	std::cout << c.graph.num_vertices() << " vertices, " << c.graph.num_edges()
	          << " edges\n";
	const codes::Bits bits = encode_compressed(c);
	const Graph decoded =
	    decode_compressed(bits, pattern, data.minimal_type(), data.alphabets());
	std::cout << bits.size() << " bits, " << std::boolalpha
	          << codes::is_isomorphic(decoded, data) << "\n";
}

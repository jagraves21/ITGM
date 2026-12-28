#include "itgm/compression/codeword.hpp"

#include <string>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/decompress.hpp"
#include "itgm/compression/header.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

codes::Bits encode_compressed(const Compressed& compressed,
                              const codes::CodeConfig& config) {
	const Scheme& scheme = compressed.scheme;
	const Graph& g = compressed.graph;
	const codes::GraphCode code(compressed.graph_type, scheme.compressed_alphabets,
	                            config);
	codes::BitWriter writer;
	if (is_lossless(scheme.mode)) {
		encode_header(writer, scheme.data_type, scheme.content,
		              scheme.mode == Mode::lossless_ports);
	}
	code.encode_to(writer, g);
	if (compressed.attachments) {
		const auto [vertices, edges] = codes::canonical_order(g, config.canonical_form);
		encode_attachments(writer, codes::relabel(g, vertices, edges),
		                   compressed.attachments->renumbered(vertices, edges), scheme);
	}
	return writer.bits();
}

Graph decode_compressed(codes::BitReader& reader, const Graph& pattern,
                        const GraphType& data_type, const Alphabets& alphabets,
                        const codes::CodeConfig& config, Mode mode) {
	if (!is_lossless(mode)) {
		throw CompressionError(std::string(mode_name(mode)) + " compression is lossy");
	}
	const GraphType content =
	    decode_header(reader, data_type, mode == Mode::lossless_ports);
	const Scheme scheme(pattern, data_type, alphabets, mode, content);
	const codes::GraphCode code(scheme.compressed_type, scheme.compressed_alphabets,
	                            config);
	const Graph graph = code.decode_from(reader);
	std::optional<Attachments> attachments;
	if (mode == Mode::lossless) {
		attachments = decode_attachments(reader, graph, scheme);
	}
	return decompress(graph, attachments, pattern, data_type, alphabets, content);
}

Graph decode_compressed(const codes::Bits& bits, const Graph& pattern,
                        const GraphType& data_type, const Alphabets& alphabets,
                        const codes::CodeConfig& config, Mode mode) {
	codes::BitReader reader(bits);
	Graph graph =
	    decode_compressed(reader, pattern, data_type, alphabets, config, mode);
	if (!reader.at_end()) {
		throw DecodeError(std::to_string(reader.remaining()) +
		                  " bits left after the codeword");
	}
	return graph;
}

} // namespace itgm::compression

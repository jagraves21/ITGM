"""Concrete codewords for compressed graphs.

A compressed graph is sent with the code of its type and alphabets (see
:class:`~itgm.compression.scheme.Scheme`). In both lossless modes a short header
comes first (see :mod:`~itgm.compression.header`). In the lossless mode the
attachments come last, in the compressed graph's canonical order, so the receiver
can rebuild the data graph with the pattern alone (the ``lossless-ports`` mode
needs no attachments).
"""

from __future__ import annotations

from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.codes.canonical import canonical_order, relabel
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.compression.attachments import decode_attachments, encode_attachments
from itgm.compression.compress import Compressed
from itgm.compression.decompress import decompress
from itgm.compression.header import decode_header, encode_header
from itgm.compression.scheme import Mode, Scheme
from itgm.errors import CompressionError, DecodeError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.graphs.labels import Alphabets


def encode_compressed(compressed: Compressed, config: CodeConfig | None = None) -> Bits:
	"""The codeword of a compressed graph, with its attachments if lossless.

	Its length is :func:`~itgm.compression.length.compressed_length`.
	"""
	config = config or CodeConfig()
	g = compressed.graph
	code = GraphCode(
		compressed.graph_type, compressed.scheme.compressed_alphabets, config
	)
	writer = BitWriter()
	scheme = compressed.scheme
	if scheme.mode.lossless:
		ports = scheme.mode is Mode.LOSSLESS_PORTS
		encode_header(writer, scheme.data_type, scheme.content, ports)
	code.encode_to(writer, g)
	if compressed.attachments is not None:
		vertex_order, edge_order = canonical_order(g, config.canonical_form)
		encode_attachments(
			writer,
			relabel(g, vertex_order, edge_order),
			compressed.attachments.renumbered(vertex_order, edge_order),
			compressed.scheme,
		)
	return writer.bits()


def decode_compressed(
	bits: Bits | str,
	pattern: Graph,
	data_type: GraphType,
	alphabets: Alphabets,
	config: CodeConfig | None = None,
	mode: Mode | str = Mode.LOSSLESS,
) -> Graph:
	"""Rebuild the data graph from a lossless codeword of
	:func:`encode_compressed`, made in ``mode`` (``lossless`` or
	``lossless-ports``).

	The result is isomorphic to the data graph.
	"""
	config = config or CodeConfig()
	mode = Mode.of(mode)
	if not mode.lossless:
		raise CompressionError(f"{mode.value} compression is lossy")
	reader = BitReader(bits)
	graph = _read_compressed(reader, pattern, data_type, alphabets, config, mode)
	if not reader.at_end():
		raise DecodeError(f"{reader.remaining()} bits left after the codeword")
	return graph


def _read_compressed(
	reader: BitReader,
	pattern: Graph,
	data_type: GraphType,
	alphabets: Alphabets,
	config: CodeConfig,
	mode: Mode,
) -> Graph:
	"""Read one lossless codeword and rebuild its data graph."""
	content = decode_header(reader, data_type, mode is Mode.LOSSLESS_PORTS)
	scheme = Scheme.of(pattern, data_type, alphabets, mode, content)
	code = GraphCode(scheme.compressed_type, scheme.compressed_alphabets, config)
	graph = code.decode_from(reader)
	attachments = None
	if mode is Mode.LOSSLESS:
		attachments = decode_attachments(reader, graph, scheme)
	return decompress(graph, attachments, pattern, data_type, alphabets, content)

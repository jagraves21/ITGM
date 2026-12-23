"""The header: what the data graph really contains, sent before the rest.

What an edge can be attached to, and whether an instance can have extra labels,
depends on the data. If the lossless modes took it from the data's *declared*
type, a graph declared as a hypergraph would pay for hyperedges it does not have,
at every attachment, and the best pattern would depend on the declared type. So
they first send one bit for each question below that the declared type leaves
open, and use the answers (the *content type*) from then on:

1. Does the data have loops? (if the type allows them)
2. Does it have hyperedges? (if the type allows them)
3. Does any vertex have more than one label? (if vertices are multi-labeled)
4. Does any undirected edge? (if undirected edges are multi-labeled)
5. Does any directed edge? (if directed edges are multi-labeled)
6. Are all its edges directed? (``lossless-ports`` only, if the type is mixed
   and its vertices are multi-labeled; it decides which edge part carries
   the vertex-label copies, see :mod:`~itgm.compression.ports`)

The header's length depends only on the declared type and the mode, never on the
pattern or the instances. A type that leaves nothing open has an empty header.
"""

from __future__ import annotations

from dataclasses import replace

from itgm.codes.bits import BitReader, BitWriter
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling

_LABELINGS = ("vertex_labeling", "undirected_labeling", "directed_labeling")


def content_type(data: Graph, data_type: GraphType) -> GraphType:
	"""``data_type`` without the features ``data`` does not use.

	Only what the header asks about is lowered: loops, hyperedges, multi-labels
	(to one label), and mixed edges (to directed ones).
	"""
	m = data.minimal_type()
	lowered: dict = {
		"loops": data_type.loops and m.loops,
		"hyper": data_type.hyper and m.hyper,
	}
	for name in _LABELINGS:
		if getattr(data_type, name) is Labeling.MULTI:
			multi = getattr(m, name) is Labeling.MULTI
			lowered[name] = Labeling.MULTI if multi else Labeling.SINGLE
	if (
		data_type.directedness is Directedness.MIXED
		and m.directedness is Directedness.DIRECTED
	):
		lowered["directedness"] = Directedness.DIRECTED
	return replace(data_type, **lowered)


def _questions(data_type: GraphType, ports: bool) -> list[tuple[str, object, object]]:
	"""The questions sent, as ``(flag, its value if yes, its value if no)``."""
	out: list[tuple[str, object, object]] = [
		(name, True, False) for name in ("loops", "hyper") if getattr(data_type, name)
	]
	for name in _LABELINGS:
		if getattr(data_type, name) is Labeling.MULTI:
			out.append((name, Labeling.MULTI, Labeling.SINGLE))
	if (
		ports
		and data_type.directedness is Directedness.MIXED
		and data_type.vertex_labeling is Labeling.MULTI
	):
		out.append(("directedness", Directedness.DIRECTED, Directedness.MIXED))
	return out


def header_length(data_type: GraphType, ports: bool) -> int:
	"""The number of header bits for data declared as ``data_type``."""
	return len(_questions(data_type, ports))


def encode_header(
	writer: BitWriter, data_type: GraphType, content: GraphType, ports: bool
) -> None:
	"""Write the header of data of type ``data_type`` and content ``content``."""
	for name, yes, _no in _questions(data_type, ports):
		writer.write(int(getattr(content, name) == yes), 1)


def decode_header(reader: BitReader, data_type: GraphType, ports: bool) -> GraphType:
	"""Read a header and return the content type.

	A question that is not sent keeps the declared type's value.
	"""
	return replace(
		data_type,
		**{
			name: yes if reader.read(1) else no
			for name, yes, no in _questions(data_type, ports)
		},
	)

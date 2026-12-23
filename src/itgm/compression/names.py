"""Names for a compressed graph's labels, so it can be saved and read."""

from __future__ import annotations

from itgm.compression.scheme import Mode, Scheme
from itgm.graphs.labels import LabelMap, LabelMaps, Part


def compressed_label_maps(
	scheme: Scheme, label_maps: LabelMaps | None = None
) -> LabelMaps:
	"""Label maps for the graphs that ``scheme`` compresses to.

	The data's labels keep their names from ``label_maps``, or are named by their
	numbers. The new labels are named as follows (a name that is already taken
	gets a ``'`` appended):

	=================  ======================================================
	Name               Label
	=================  ======================================================
	``Λ``              a vertex that stands for an instance
	``bridge``         a bridge vertex (``β`` in the theory)
	``port:x``         the port of pattern vertex ``x`` on an undirected edge
	``tail:x``         its port on a directed edge's tail
	``head:x``         its port on a directed edge's head
	``edge:k``         the label naming pattern edge ``k``
	``label:NAME``     the copy of the vertex label ``NAME``
	=================  ======================================================

	All but ``Λ`` occur only in the ``lossless-ports`` mode. An edge part with no
	new labels and no names gets no label map.
	"""
	label_maps = label_maps or LabelMaps()
	sizes = scheme.compressed_alphabets
	new: dict[Part, dict[int, str]] = {part: {} for part in Part}
	vertex = new[Part.VERTEX]
	vertex[scheme.lam] = "Λ"
	if scheme.mode is Mode.LOSSLESS_PORTS:
		layout = scheme.ports
		vertex[layout.bridge] = "bridge"
		for x in range(scheme.pattern.num_vertices):
			for part in layout.ports:
				directed = part is Part.DIRECTED
				new[part][layout.port(part, x)] = (
					f"{'tail' if directed else 'port'}:{x}"
				)
				if directed:
					new[part][layout.port(part, x, head=True)] = f"head:{x}"
		for k, (part, label) in layout.pattern_edge_index.items():
			new[part][label] = f"edge:{k}"
		if layout.copies is not None:
			part, base = layout.copies
			names = label_maps.vertex
			for i in range(scheme.alphabets.vertex):
				known = names is not None and i < len(names)
				new[part][base + i] = f"label:{names.name(i) if known else i}"

	maps = {}
	for part in Part:
		old = label_maps.get(part)
		if old is None and not new[part]:
			continue
		names: list[str] = []
		taken: set[str] = set()
		for i in range(sizes.size(part)):
			if i in new[part]:
				name = new[part][i]
			elif old is not None and i < len(old):
				name = str(old.name(i))
			else:
				name = str(i)
			while name in taken:
				name += "'"
			taken.add(name)
			names.append(name)
		maps[part.value] = LabelMap(names)
	return LabelMaps(**maps)

"""Hypothesis strategies shared by the tests."""

from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, Labeling, UndirectedEdge


@st.composite
def label_sets(draw, labeling: Labeling, alphabet: int):
	"""A label set that fits ``labeling`` over an alphabet of size ``alphabet``."""
	if labeling is Labeling.NONE:
		return frozenset()
	if labeling is Labeling.SINGLE:
		return frozenset({draw(st.integers(0, alphabet - 1))})
	return draw(st.frozensets(st.integers(0, alphabet - 1), min_size=1))


@st.composite
def graphs(draw, max_vertices: int = 6, max_edges: int = 8):
	"""A random general graph: any directedness, hyperedges, loops and labels."""
	n = draw(st.integers(1, max_vertices))
	sizes = [draw(st.integers(1, 4)) for _ in range(3)]
	vl, ul, dl = (draw(st.sampled_from(Labeling)) for _ in range(3))
	vertices = st.frozensets(st.integers(0, n - 1), min_size=1)
	edges = []
	for _ in range(draw(st.integers(0, max_edges))):
		if draw(st.booleans()):
			edges.append(UndirectedEdge(draw(vertices), draw(label_sets(ul, sizes[1]))))
		else:
			edges.append(
				DirectedEdge(
					draw(vertices), draw(vertices), draw(label_sets(dl, sizes[2]))
				)
			)
	vertex_labels = [draw(label_sets(vl, sizes[0])) for _ in range(n)]
	return Graph(n, edges, vertex_labels, Alphabets(*sizes))

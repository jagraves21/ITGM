"""Hypothesis strategies shared by the tests."""

from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, Labeling, Part, UndirectedEdge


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


@st.composite
def _edge_between(draw, vertices, directed: bool, simple: bool, labels):
	"""An edge on ``vertices`` (a list), as a non-hyper loopless edge if ``simple``."""
	if simple:
		pair = draw(
			st.lists(st.sampled_from(vertices), min_size=2, max_size=2, unique=True)
		)
		if directed:
			return DirectedEdge(pair[0], pair[1], labels)
		return UndirectedEdge(pair, labels)
	some = st.frozensets(st.sampled_from(vertices), min_size=1, max_size=3)
	if directed:
		return DirectedEdge(draw(some), draw(some), labels)
	return UndirectedEdge(draw(some), labels)


@st.composite
def compression_cases(
	draw,
	max_pattern_vertices: int = 3,
	max_pattern_edges: int = 3,
	max_instances: int = 3,
	max_extra_vertices: int = 3,
	max_extra_edges: int = 8,
	simple: bool | None = None,
):
	"""A data graph, a pattern and disjoint instances of it: ``(D, H, instances)``.

	The data graph is built from copies of the pattern (with extra labels where a
	part is multi-labeled), extra vertices and random extra edges anywhere, then
	its vertices and edges are shuffled. With ``simple`` every edge has two
	distinct vertices and no two edges are parallel.
	"""
	from itgm.compression import Instance

	if simple is None:
		simple = draw(st.booleans())
	sizes = [draw(st.integers(1, 3)) for _ in range(3)]
	vl, ul, dl = (draw(st.sampled_from(Labeling)) for _ in range(3))
	kinds = draw(st.sampled_from(["u", "d", "ud"]))
	p = draw(st.integers(2 if simple else 1, max_pattern_vertices))
	k = draw(st.integers(1, max_instances))
	r = draw(st.integers(0, max_extra_vertices))
	n = k * p + r

	def edge_labels(directed: bool):
		return label_sets(dl if directed else ul, sizes[2 if directed else 1])

	def superset(labels: frozenset[int], labeling: Labeling, size: int):
		if labeling is not Labeling.MULTI:
			return labels
		return labels | draw(st.frozensets(st.integers(0, size - 1), max_size=2))

	pattern_edges = []
	seen = set()
	for _ in range(draw(st.integers(0, max_pattern_edges))):
		directed = kinds == "d" or (kinds == "ud" and draw(st.booleans()))
		e = draw(
			_edge_between(list(range(p)), directed, simple, draw(edge_labels(directed)))
		)
		if simple and e.endpoint_key() in seen:
			continue
		seen.add(e.endpoint_key())
		pattern_edges.append(e)
	pattern_vlabels = [draw(label_sets(vl, sizes[0])) for _ in range(p)]
	alphabets = Alphabets(*sizes)
	pattern = Graph(p, pattern_edges, pattern_vlabels, alphabets)

	perm = draw(st.permutations(range(n)))
	vlabels: list[frozenset[int]] = [frozenset()] * n
	edges = []  # (edge, (instance, pattern edge) or None)
	for i in range(k):
		f = [perm[i * p + x] for x in range(p)]
		for x in range(p):
			vlabels[f[x]] = superset(pattern_vlabels[x], vl, sizes[0])
		for j, h in enumerate(pattern_edges):
			labels = superset(
				h.labels,
				dl if h.part is Part.DIRECTED else ul,
				sizes[2 if h.part is Part.DIRECTED else 1],
			)
			if isinstance(h, UndirectedEdge):
				e = UndirectedEdge({f[x] for x in h.vertices}, labels)
			else:
				e = DirectedEdge({f[x] for x in h.tail}, {f[x] for x in h.head}, labels)
			edges.append((e, (i, j)))
	for j in range(r):
		vlabels[perm[k * p + j]] = draw(label_sets(vl, sizes[0]))
	keys = {e.endpoint_key() for e, _ in edges}
	for _ in range(draw(st.integers(0, max_extra_edges))):
		directed = kinds == "d" or (kinds == "ud" and draw(st.booleans()))
		if simple and n < 2:
			break
		e = draw(
			_edge_between(list(range(n)), directed, simple, draw(edge_labels(directed)))
		)
		if simple and e.endpoint_key() in keys:
			continue
		keys.add(e.endpoint_key())
		edges.append((e, None))

	order = draw(st.permutations(range(len(edges))))
	data = Graph(n, [edges[e][0] for e in order], vlabels, alphabets)
	where = {edges[e][1]: pos for pos, e in enumerate(order) if edges[e][1] is not None}
	instances = [
		Instance(
			[perm[i * p + x] for x in range(p)],
			[where[(i, j)] for j in range(len(pattern_edges))],
		)
		for i in range(k)
	]
	return data, pattern, instances


@st.composite
def collection_cases(draw, max_graphs: int = 4):
	"""A collection of graphs, a pattern and disjoint instances of it in each graph:
	``([D_1, ...], H, [instances in D_1, ...])``.

	The graphs are parts of one data graph of :func:`compression_cases`, pulled apart:
	each instance and each other vertex goes to some graph, and an edge between two
	graphs is dropped.
	"""
	from itgm.compression import Instance

	data, pattern, instances = draw(compression_cases(max_instances=4))
	count = draw(st.integers(1, max_graphs))
	home = {}
	for x in instances:
		i = draw(st.integers(0, count - 1))
		home.update(dict.fromkeys(x.vertices, i))
	for v in range(data.num_vertices):
		if v not in home:
			home[v] = draw(st.integers(0, count - 1))
	graphs, numbers = pull_apart(data, [home[v] for v in range(data.num_vertices)])
	lists = [
		[
			Instance([new[v] for v in x.vertices], [place[e] for e in x.edges])
			for x in instances
			if x.vertices[0] in new
		]
		for new, place in numbers
	]
	return graphs, pattern, lists


def pull_apart(data, home):
	"""The graphs that ``data`` falls into when vertex ``v`` goes to graph ``home[v]``
	and the edges between two graphs are dropped. With them, for each graph, the new
	numbers of its vertices and edges by their old ones."""
	graphs, numbers = [], []
	for i in sorted(set(home)):
		vertices = [v for v in range(data.num_vertices) if home[v] == i]
		new = {v: r for r, v in enumerate(vertices)}
		kept = [e for e, edge in enumerate(data.edges) if edge.all_vertices() <= {*new}]
		edges = []
		for e in kept:
			edge = data.edges[e]
			if isinstance(edge, UndirectedEdge):
				ends = {new[v] for v in edge.vertices}
				edges.append(UndirectedEdge(ends, edge.labels))
			else:
				tail = {new[v] for v in edge.tail}
				head = {new[v] for v in edge.head}
				edges.append(DirectedEdge(tail, head, edge.labels))
		labels = [data.vertex_labels[v] for v in vertices]
		graphs.append(Graph(len(vertices), edges, labels, data.alphabets))
		numbers.append((new, {e: r for r, e in enumerate(kept)}))
	return graphs, numbers

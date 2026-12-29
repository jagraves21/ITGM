"""Shared helpers for the mining tests."""

from itertools import combinations

from hypothesis import strategies as st

from itgm import Alphabets, Dataset, DirectedEdge, Graph, Labeling, UndirectedEdge
from itgm.codes import canonical_graph
from tests.strategies import label_sets, pull_apart

SINGLE = (Labeling.NONE, Labeling.SINGLE)
ANY = tuple(Labeling)


def undirected(n, pairs, labels=None):
	return Graph(n, [UndirectedEdge(p) for p in pairs], labels)


def star(k):
	return undirected(k + 1, [(0, i) for i in range(1, k + 1)])


def cycle(k):
	return undirected(k, [(i, (i + 1) % k) for i in range(k)])


def complete(k):
	return undirected(k, combinations(range(k), 2))


def bipartite(a, b):
	return undirected(a + b, [(i, a + j) for i in range(a) for j in range(b)])


@st.composite
def mining_graphs(draw, max_vertices=6, max_edges=7, connected=False, labelings=SINGLE):
	"""A random graph of any type, without multi-labels unless ``labelings`` says so.

	Half of them have only simple edges between two vertices, and the rest can have
	loops, hyperedges and parallel edges.
	"""
	n = draw(st.integers(1, max_vertices))
	vl, ul, dl = (draw(st.sampled_from(labelings)) for _ in range(3))
	# An unlabeled part has no alphabet, so that viewing it as labeled costs the
	# same for every graph.
	sizes = [draw(st.integers(1, 2)) if x else 0 for x in (vl, ul, dl)]
	kinds = draw(st.sampled_from(["u", "d", "ud"]))
	simple = draw(st.booleans())
	some = st.frozensets(st.integers(0, n - 1), min_size=1, max_size=3)
	pair = st.lists(st.integers(0, n - 1), min_size=2, max_size=2, unique=True)
	edges, seen, touched = [], set(), set()
	for _ in range(draw(st.integers(1 if connected else 0, max_edges))):
		if simple and n < 2:
			break
		tail, head = draw(pair) if simple else (draw(some), draw(some))
		if kinds == "d" or (kinds == "ud" and draw(st.booleans())):
			edge = DirectedEdge(tail, head, draw(label_sets(dl, sizes[2])))
		else:
			ends = {tail, head} if simple else head
			edge = UndirectedEdge(ends, draw(label_sets(ul, sizes[1])))
		if simple and edge.endpoint_key() in seen:
			continue
		if connected and edges and touched.isdisjoint(edge.all_vertices()):
			continue
		seen.add(edge.endpoint_key())
		touched |= edge.all_vertices()
		edges.append(edge)
	labels = [draw(label_sets(vl, sizes[0])) for _ in range(n)]
	if connected:
		return subgraph(n, edges, labels, Alphabets(*sizes))
	return Graph(n, edges, labels, Alphabets(*sizes))


def subgraph(n, edges, labels, alphabets):
	"""The graph of ``edges`` and the vertices they touch, renumbered in order."""
	used = sorted({v for e in edges for v in e.all_vertices()}) or [0]
	new = {v: i for i, v in enumerate(used)}
	return relabel_ends(edges, new, [labels[v] for v in used], alphabets)


def edge_subgraph(g, chosen):
	"""``D[S]`` for a set ``S`` of edge numbers, and its vertices in ``g``."""
	edges = [g.edges[e] for e in chosen]
	used = sorted({v for e in edges for v in e.all_vertices()})
	return subgraph(g.num_vertices, edges, g.vertex_labels, g.alphabets), used


def is_connected(g, chosen):
	left = [g.edges[e].all_vertices() for e in chosen]
	reached = left.pop()
	while left:
		near = [s for s in left if s & reached]
		if not near:
			return False
		left = [s for s in left if not s & reached]
		reached = reached.union(*near)
	return True


def multi_label_graphs(max_vertices=4, max_edges=4, connected=False):
	return mining_graphs(max_vertices, max_edges, connected, ANY)


@st.composite
def mining_collections(draw, max_vertices=9, max_edges=9, labelings=ANY, most=4):
	"""A collection of 2 to ``most`` graphs: one of :func:`mining_graphs` pulled apart,
	and some of the parts more than once."""
	data = draw(mining_graphs(max_vertices, max_edges, labelings=labelings))
	n = data.num_vertices
	home = draw(st.lists(st.integers(0, most - 2), min_size=n, max_size=n))
	graphs, _ = pull_apart(data, home)
	more = draw(
		st.lists(
			st.sampled_from(graphs),
			min_size=2 - min(len(graphs), 2),
			max_size=most - len(graphs),
		)
	)
	return Dataset([*graphs, *more])


def identity(pattern, vertices, edges):
	"""An instance as a set of edges and a set of the labels it uses."""
	return (
		frozenset(edges),
		frozenset(
			[
				(v, label)
				for v, x in zip(vertices, pattern.vertex_labels, strict=True)
				for label in (x or [None])
			]
		),
		frozenset(
			(e, label)
			for e, h in zip(edges, pattern.edges, strict=True)
			for label in h.labels
		),
	)


def identities(pattern, instances):
	return {identity(pattern, x.vertices, x.edges) for x in instances}


def _choices(sets, extra):
	"""Every way to pick a non-empty part of each non-empty set, with ``extra``
	members more than one of each: ``(the parts, how many extra are left)``."""
	if not sets:
		yield (), extra
		return
	first, *rest = sets
	most = min(len(first), extra + 1)
	for k in range(1, most + 1) if first else [0]:
		for part in combinations(sorted(first), k):
			for parts, left in _choices(rest, extra - max(k - 1, 0)):
				yield (frozenset(part), *parts), left


def brute_force(data, max_size, vertices=False):
	"""Every pattern with at least one edge and size at most ``max_size``, by trying
	every edge set and every choice of labels: ``{canonical graph: {identity: (the
	instance's own graph, its vertices, its edges)}}``. With ``vertices``, the
	patterns without edges too."""
	found = {}

	def add(chosen, used):
		sets = [data.vertex_labels[v] for v in used]
		sets += [data.edges[e].labels for e in chosen]
		for parts, _ in _choices(sets, max_size - len(chosen)):
			labels = dict(zip(used, parts, strict=False))
			edges = [
				UndirectedEdge(e.vertices, x)
				if isinstance(e, UndirectedEdge)
				else DirectedEdge(e.tail, e.head, x)
				for e, x in zip(
					[data.edges[e] for e in chosen], parts[len(used) :], strict=True
				)
			]
			new = {v: i for i, v in enumerate(used)}
			g = relabel_ends(edges, new, [labels[v] for v in used], data.alphabets)
			mine = found.setdefault(canonical_graph(g), {})
			mine[identity(g, used, chosen)] = (g, used, chosen)

	if vertices:
		for v in range(data.num_vertices):
			add((), [v])
	for size in range(1, max_size + 1):
		for chosen in combinations(range(data.num_edges()), size):
			if is_connected(data, chosen):
				add(chosen, sorted(touched(data, chosen)))
	return found


def relabel_ends(edges, new, labels, alphabets):
	"""The graph of ``edges`` with each vertex ``v`` renamed ``new[v]``."""
	moved = [
		UndirectedEdge({new[v] for v in e.vertices}, e.labels)
		if isinstance(e, UndirectedEdge)
		else DirectedEdge({new[v] for v in e.tail}, {new[v] for v in e.head}, e.labels)
		for e in edges
	]
	return Graph(len(new), moved, labels, alphabets)


def most_disjoint(sets):
	"""The most of these sets that share no element."""
	sets = list(set(sets))

	def most(i, used):
		if i == len(sets):
			return 0
		best = most(i + 1, used)
		if used.isdisjoint(sets[i]):
			best = max(best, 1 + most(i + 1, used | sets[i]))
		return best

	return most(0, frozenset())


def touched(data, chosen):
	"""The vertices of a set of data edges."""
	return frozenset().union(*(data.edges[e].all_vertices() for e in chosen))

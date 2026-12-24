"""Shared helpers for the mining tests."""

from itertools import combinations

from hypothesis import strategies as st

from itgm import Alphabets, DirectedEdge, Graph, Labeling, UndirectedEdge
from itgm.codes import canonical_graph
from tests.strategies import label_sets

SINGLE = (Labeling.NONE, Labeling.SINGLE)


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
def single_label_graphs(draw, max_vertices=6, max_edges=7, connected=False):
	"""A random graph of any type without multi-labels.

	Half of them have only simple edges between two vertices, and the rest can have
	loops, hyperedges and parallel edges.
	"""
	n = draw(st.integers(1, max_vertices))
	vl, ul, dl = (draw(st.sampled_from(SINGLE)) for _ in range(3))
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
	moved = [
		UndirectedEdge({new[v] for v in e.vertices}, e.labels)
		if isinstance(e, UndirectedEdge)
		else DirectedEdge({new[v] for v in e.tail}, {new[v] for v in e.head}, e.labels)
		for e in edges
	]
	return Graph(len(used), moved, [labels[v] for v in used], alphabets)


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


def brute_force(data, max_size):
	"""Every pattern with 1 to ``max_size`` edges, by trying every edge set:
	``{canonical graph: set of its instances, as sets of edges}``."""
	found = {}
	for size in range(1, max_size + 1):
		for chosen in combinations(range(data.num_edges()), size):
			if is_connected(data, chosen):
				form = canonical_graph(edge_subgraph(data, chosen)[0])
				found.setdefault(form, set()).add(frozenset(chosen))
	return found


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

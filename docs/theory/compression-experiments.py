"""The experiments behind "Weaknesses and Biases" in compression.md.

Each experiment builds small graphs whose instances are known by construction
and prints the MDL score of one or more patterns under the three compression
modes. Run it from the repository root:

    python docs/theory/compression-experiments.py

Its output is compression-experiments.txt, which the tests compare against.
Every length is exact (in bits), with the default code settings.
"""

import random

from itgm import Alphabets, Graph, GraphBuilder, GraphType, Labeling, UndirectedEdge
from itgm.compression import Instance, Mode, compressed_length, mdl_score

MODES = (Mode.COLLAPSING, Mode.NON_COLLAPSING, Mode.LOSSLESS)


def header(title: str) -> None:
	print()
	print(title)
	print("-" * len(title))


def table(rows, columns) -> None:
	"""Print rows of (name, values...) as an aligned table."""
	widths = [max(len(str(x)) for x in col) for col in zip(columns, *rows, strict=True)]
	for row in [columns, *rows]:
		print("  ".join(str(x).rjust(w) for x, w in zip(row, widths, strict=True)))


def scores(data, pattern, instances, graph_type=None) -> list[str]:
	"""``L(H) + L(D|H)`` in each mode, then L(D)."""
	out = []
	for mode in MODES:
		s = mdl_score(data, pattern, instances, mode, graph_type)
		out.append(s.total)
	out.append(s.uncompressed)
	return out


def builder(n: int) -> GraphBuilder:
	b = GraphBuilder()
	b.add_vertices(n)
	return b


# -- 1. Collapsing merges parallel edges: shared neighbors look like compression ------


def hubs() -> None:
	header("1. Collapsing rewards instances with shared neighbors")
	print("8 triangles; each triangle vertex has one edge to an outside vertex.")
	print("'spread': 3 different outside vertices per triangle (a leaf each).")
	print("'shared': 1 outside vertex per triangle, joined to all three, plus")
	print("2 isolated vertices, so both graphs have the same counts and L(D).")
	triangle = Graph(3, [UndirectedEdge(e) for e in [(0, 1), (1, 2), (0, 2)]])
	rows = []
	for variant in ("spread", "shared"):
		b = GraphBuilder()
		instances = []
		for _ in range(8):
			t = list(b.add_vertices(3))
			edges = [b.add_edge(e) for e in [(t[0], t[1]), (t[1], t[2]), (t[0], t[2])]]
			instances.append(Instance(t, edges))
			if variant == "spread":
				for v in t:
					b.add_edge([v, b.add_vertex()])
			else:
				hub = b.add_vertex()
				for v in t:
					b.add_edge([v, hub])
				b.add_vertices(2)
		rows.append((variant, *scores(b.build(), triangle, instances)))
	table(rows, ("data", "collapsing", "non-collapsing", "lossless", "L(D)"))


# -- 2. Collapsing drops loops: sparse patterns spanning dense instances ------------


def cliques() -> None:
	header("2. Collapsing rewards sparse patterns that span dense instances")
	print("8 copies of K4, each joined by one edge to a vertex of a ring of 8")
	print("connector vertices. Every pattern below has one instance per K4, on")
	print("the same 4 vertices; the K4 edges a pattern leaves out become loops.")
	patterns = {
		"K4": [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)],
		"C4": [(0, 1), (1, 2), (2, 3), (0, 3)],
		"path P4": [(0, 1), (1, 2), (2, 3)],
		"star K1,3": [(0, 1), (0, 2), (0, 3)],
		"4 vertices": [],
	}
	b = GraphBuilder()
	blocks, cliques_edges = [], []
	for _ in range(8):
		q = list(b.add_vertices(4))
		blocks.append(q)
		cliques_edges.append(
			{(i, j): b.add_edge([q[i], q[j]]) for i in range(4) for j in range(i + 1, 4)}
		)
	ring = list(b.add_vertices(8))
	for i in range(8):
		b.add_edge([ring[i], ring[(i + 1) % 8]])
		b.add_edge([ring[i], blocks[i][0]])
	data = b.build()
	rows = []
	for name, edges in patterns.items():
		h = Graph(4, [UndirectedEdge(e) for e in edges])
		instances = [
			Instance(q, [ce[e] for e in edges])
			for q, ce in zip(blocks, cliques_edges, strict=True)
		]
		rows.append((name, *scores(data, h, instances)))
	table(rows, ("pattern", "collapsing", "non-collapsing", "lossless", "L(D)"))


# -- 3. Lossy modes drop leftover labels: vague patterns look as good ---------------


def labels() -> None:
	header("3. Lossy modes reward vague patterns in multi-labeled data")
	print("10 edges whose ends carry {A, B} and {C, D}, in a ring of 20 vertices")
	print("labeled {A} or {C}. 'specific' is {A, B}-{C, D}; 'vague' is {A}-{C};")
	print("both have the same 10 instances.")
	a, b_, c, d = range(4)
	t = GraphType(vertex_labeling=Labeling.MULTI)
	alphabets = Alphabets(4, 0, 0)
	g = GraphBuilder(alphabets)
	instances = []
	for _ in range(10):
		x, y = g.add_vertex({a, b_}), g.add_vertex({c, d})
		instances.append(Instance([x, y], [g.add_edge([x, y])]))
	ring = [g.add_vertex({a} if i % 2 else {c}) for i in range(20)]
	for i in range(20):
		g.add_edge([ring[i], ring[(i + 1) % 20]])
	for i, inst in enumerate(instances):
		g.add_edge([inst.vertices[0], ring[2 * i]])
	data = g.build()
	rows = []
	for name, (lx, ly) in {"specific": ({a, b_}, {c, d}), "vague": ({a}, {c})}.items():
		h = Graph(2, [UndirectedEdge({0, 1})], [lx, ly], alphabets)
		rows.append((name, *scores(data, h, instances, t)))
	table(rows, ("pattern", "collapsing", "non-collapsing", "lossless", "L(D)"))


# -- 4. Hyperedges shrink ------------------------------------------------------------


def hyperedges() -> None:
	header("4. Lossy modes reward patterns that absorb several hyperedge members")
	print("10 copies of the edge {x, y}, each with two outside vertices o, o'.")
	print("'two inside': hyperedge {o, x, y} and edge {o, o'}.")
	print("'one inside': hyperedge {o, o', x} and edge {o, y}.")
	print("Same counts and L(D); the pattern is the edge {x, y}.")
	h = Graph(2, [UndirectedEdge({0, 1})])
	rows = []
	for variant in ("two inside", "one inside"):
		b = GraphBuilder()
		instances = []
		for _ in range(10):
			x, y, o, o2 = b.add_vertices(4)
			instances.append(Instance([x, y], [b.add_edge([x, y])]))
			if variant == "two inside":
				b.add_edge([o, x, y])
				b.add_edge([o, o2])
			else:
				b.add_edge([o, o2, x])
				b.add_edge([o, y])
		rows.append((variant, *scores(b.build(), h, instances)))
	table(rows, ("data", "collapsing", "non-collapsing", "lossless", "L(D)"))


# -- 5. Bridges: lossless lengths depend on how each instance is mapped -------------


def bridges() -> None:
	header("5. Lossless compression depends on how instances are mapped")
	print("A path of 24 vertices, compressed by the 12 edges v0v1, v2v3, ...")
	print("with the pattern x-y. 'same way': every instance maps x to its left")
	print("end, so each joining edge goes from a y to an x and needs a bridge.")
	print("'alternating': every other instance is flipped, so joining edges go")
	print("y-y or x-x and need none.")
	b = builder(24)
	edges = [b.add_edge([i, i + 1]) for i in range(23)]
	data = b.build()
	h = Graph(2, [UndirectedEdge({0, 1})])
	rows = []
	for variant in ("same way", "alternating"):
		instances = []
		for i in range(12):
			pair = [2 * i, 2 * i + 1]
			if variant == "alternating" and i % 2:
				pair.reverse()
			instances.append(Instance(pair, [edges[2 * i]]))
		rows.append((variant, *scores(data, h, instances)))
	table(rows, ("mapping", "collapsing", "non-collapsing", "lossless", "L(D)"))


# -- 6. Lossless ports cost every edge ------------------------------------------------


def ports() -> None:
	header("6. Lossless ports cost bits on every edge, touched or not")
	print("A random simple graph with 200 vertices and 400 edges, and 5 planted")
	print("paths with p vertices. L(D|H) in each mode; the last column is the")
	print("lossless cost over non-collapsing, per edge of the compressed graph.")
	rows = []
	for p in (2, 3, 4, 6, 8):
		rng = random.Random(p)
		n, m = 200, 400
		b = builder(n)
		instances = []
		used = set()
		for i in range(5):
			path = list(range(i * p, (i + 1) * p))
			es = []
			for u, v in zip(path, path[1:], strict=False):
				es.append(b.add_edge([u, v]))
				used.add((u, v))
			instances.append(Instance(path, es))
		while b.num_edges < m:
			u, v = sorted(rng.sample(range(n), 2))
			if (u, v) not in used:
				used.add((u, v))
				b.add_edge([u, v])
		data = b.build()
		h = Graph(p, [UndirectedEdge({i, i + 1}) for i in range(p - 1)])
		lengths = [compressed_length(data, h, instances, mode) for mode in MODES]
		edges_left = m - 5 * (p - 1)
		extra = (lengths[2] - lengths[1]) / edges_left
		rows.append((p, *lengths, f"{extra:.2f}"))
	table(
		rows,
		("p", "collapsing", "non-collapsing", "lossless", "lossless extra/edge"),
	)


def main() -> None:
	print("MDL scores L(H) + L(D|H), in bits, unless a table says otherwise.")
	hubs()
	cliques()
	labels()
	hyperedges()
	bridges()
	ports()


if __name__ == "__main__":
	main()

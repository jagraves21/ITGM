"""The experiments behind "Weaknesses and Biases" in compression.md.

Each experiment builds small graphs whose instances are known by construction
and prints the MDL score of one or more patterns under the three compression
modes. Run it from the repository root:

    python docs/theory/compression-experiments.py

Its output is compression-experiments.txt, which the tests compare against.
Every length is exact (in bits), with the default code settings.
"""

import random
from dataclasses import replace

from itgm import (
	Alphabets,
	DirectedEdge,
	Graph,
	GraphBuilder,
	GraphType,
	Labeling,
	UndirectedEdge,
)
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


def k4_ring():
	"""8 copies of K4 and a ring of connectors; the K4s' vertices and edges."""
	b = GraphBuilder()
	blocks, cliques_edges = [], []
	for _ in range(8):
		q = list(b.add_vertices(4))
		blocks.append(q)
		cliques_edges.append(
			{
				(i, j): b.add_edge([q[i], q[j]])
				for i in range(4)
				for j in range(i + 1, 4)
			}
		)
	ring = list(b.add_vertices(8))
	for i in range(8):
		b.add_edge([ring[i], ring[(i + 1) % 8]])
		b.add_edge([ring[i], blocks[i][0]])
	return b.build(), blocks, cliques_edges


K4_PATTERNS = {
	"K4": [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)],
	"C4": [(0, 1), (1, 2), (2, 3), (0, 3)],
	"path P4": [(0, 1), (1, 2), (2, 3)],
	"star K1,3": [(0, 1), (0, 2), (0, 3)],
	"4 vertices": [],
}


def k4_pattern(name, blocks, cliques_edges):
	edges = K4_PATTERNS[name]
	h = Graph(4, [UndirectedEdge(e) for e in edges])
	instances = [
		Instance(q, [ce[e] for e in edges])
		for q, ce in zip(blocks, cliques_edges, strict=True)
	]
	return h, instances


def cliques() -> None:
	header("2. Collapsing rewards sparse patterns that span dense instances")
	print("8 copies of K4, each joined by one edge to a vertex of a ring of 8")
	print("connector vertices. Every pattern below has one instance per K4, on")
	print("the same 4 vertices; the K4 edges a pattern leaves out become loops.")
	data, blocks, cliques_edges = k4_ring()
	rows = []
	for name in K4_PATTERNS:
		h, instances = k4_pattern(name, blocks, cliques_edges)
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


# -- 5. Lossy modes do not pay for attachments ---------------------------------------


def attachments() -> None:
	header("5. Lossy modes do not pay for where edges attach")
	print("A random simple graph with 200 vertices and 400 edges, and 5 planted")
	print("paths with p vertices, compressed by the path pattern. The lossless")
	print("mode pays for the attachments of every edge end at an instance; the")
	print("lossy modes drop them, and the dropped cost grows with p.")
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
		ends = sum(
			1
			for inst in instances
			for v in inst.vertices
			for e in data.incident_edges(v)
			if e not in inst.edges
		)
		extra = lengths[2] - lengths[1]
		rows.append((p, *lengths, ends, extra, f"{extra / ends:.2f}"))
	columns = ("p", "collapsing", "non-collapsing", "lossless", "ends", "attachments")
	table(rows, (*columns, "bits/end"))


# -- 6. The choice of instances ------------------------------------------------------


def choice() -> None:
	header("6. The choice of instances changes L(D|H)")
	print("The thesis's Example 7.2: four instances of M' in M, no two disjoint,")
	print("so each maximal choice is a single instance. L(D|H) for each choice.")
	b = GraphBuilder()
	alpha, beta = 0, 1
	sigma, tau = 0, 1
	names = "abcdef"
	v = {
		x: b.add_vertex(label)
		for x, label in zip(names, [0, 1, 1, 1, 0, 1], strict=True)
	}
	arcs = {}
	for name, label in [
		("ba", sigma),
		("bc", tau),
		("bd", tau),
		("be", sigma),
		("ca", sigma),
		("ce", sigma),
		("cf", tau),
		("de", sigma),
		("fe", sigma),
	]:
		arcs[name] = b.add_arc(v[name[0]], v[name[1]], label)
	data = b.build()
	pattern = Graph(
		3,
		[DirectedEdge(1, 0, sigma), DirectedEdge(1, 2, tau), DirectedEdge(2, 0, sigma)],
		[{alpha}, {beta}, {beta}],
		data.alphabets,
	)
	rows = []
	for name, (x, y, z) in {
		"M'_1 on a, b, c": "abc",
		"M'_2 on b, c, e": "ebc",
		"M'_3 on b, d, e": "ebd",
		"M'_4 on c, e, f": "ecf",
	}.items():
		inst = Instance([v[x], v[y], v[z]], [arcs[y + x], arcs[y + z], arcs[z + x]])
		lengths = [compressed_length(data, pattern, [inst], mode) for mode in MODES]
		rows.append((name, *lengths))
	table(rows, ("instance", "collapsing", "non-collapsing", "lossless"))


# -- 7. The declared data type --------------------------------------------------------


def declared_type() -> None:
	header("7. The data type the scores use can change the best pattern")
	print("The K4 graph of experiment 2 as its minimal type (a simple graph) and")
	print("as a simple graph that allows loops. Collapsing drops the loops only")
	print("when the type forbids them; lossless ends at a loop allow one more")
	print("set when the type allows loops.")
	data, blocks, cliques_edges = k4_ring()
	simple = data.minimal_type()
	loops = replace(simple, loops=True)
	rows = []
	for name in ("K4", "path P4", "4 vertices"):
		h, instances = k4_pattern(name, blocks, cliques_edges)
		row = [name]
		for mode in (Mode.COLLAPSING, Mode.LOSSLESS):
			for t in (simple, loops):
				row.append(mdl_score(data, h, instances, mode, t).total)
		rows.append(row)
	table(
		rows,
		(
			"pattern",
			"collapsing (simple)",
			"collapsing (loops)",
			"lossless (simple)",
			"lossless (loops)",
		),
	)


def main() -> None:
	print("MDL scores L(H) + L(D|H), in bits, unless a table says otherwise.")
	hubs()
	cliques()
	labels()
	hyperedges()
	attachments()
	choice()
	declared_type()


if __name__ == "__main__":
	main()

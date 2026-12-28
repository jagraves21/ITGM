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
from pathlib import Path

from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Graph,
	GraphBuilder,
	GraphType,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.codes import GraphCode
from itgm.compression import (
	Instance,
	Mode,
	Scheme,
	collection_length,
	compressed_length,
	compressed_stats,
	find_in_collection,
	list_length,
	mdl_score,
	select_in_collection,
	select_instances,
)
from itgm.compression.attachments import choices, end_sizes
from itgm.io import read_graph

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


def planted_paths(p: int):
	"""A random simple graph with 200 vertices and 400 edges, with 5 paths of
	``p`` vertices planted in it: (data, path pattern, instances)."""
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
	h = Graph(p, [UndirectedEdge({i, i + 1}) for i in range(p - 1)])
	return b.build(), h, instances


def attachments() -> None:
	header("5. Lossy modes do not pay for where edges attach")
	print("A random simple graph with 200 vertices and 400 edges, and 5 planted")
	print("paths with p vertices, compressed by the path pattern. The lossless")
	print("mode pays for the attachments of every edge end at an instance; the")
	print("lossy modes drop them, and the dropped cost grows with p.")
	rows = []
	for p in (2, 3, 4, 6, 8):
		data, h, instances = planted_paths(p)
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

	print()
	print("Equally many instances need not give equal lengths, even without")
	print("hyperedges. 10 triangles and 10 paths with 3 vertices, joined in a ring;")
	print("the pattern is the path with 3 vertices. Each triangle leaves a loop,")
	print("which has one 1 in its column of the incidence matrix, not two.")
	b = GraphBuilder()
	inside, outside = [], []
	ring = []
	for i in range(20):
		x, y, z = b.add_vertices(3)
		inst = Instance([x, y, z], [b.add_edge([x, y]), b.add_edge([y, z])])
		if i % 2:
			outside.append(inst)
		else:
			b.add_edge([x, z])
			inside.append(inst)
		ring.append((x, z))
	for i, (_, z) in enumerate(ring):
		b.add_edge([z, ring[(i + 1) % len(ring)][0]])
	data = b.build()
	h = Graph(3, [UndirectedEdge({0, 1}), UndirectedEdge({1, 2})])
	rows = []
	for name, instances in (("10 in triangles", inside), ("10 paths", outside)):
		stats, _ = compressed_stats(data, h, instances, Mode.NON_COLLAPSING)
		lengths = [compressed_length(data, h, instances, mode) for mode in MODES[1:]]
		rows.append((name, stats.num_undirected, stats.ones_plus, *lengths))
	table(rows, ("instances", "edges", "ones", "non-collapsing", "lossless"))


# -- 7. The declared data type --------------------------------------------------------


def declared_type() -> None:
	header("7. The data type the scores use can change the best pattern")
	print("The K4 graph of experiment 2 as its minimal type (a simple graph) and")
	print("as a simple graph that allows loops. Collapsing drops the loops only")
	print("when the type forbids them; lossless pays one header bit for every")
	print("pattern.")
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


# -- 8. Attachments versus port labels ---------------------------------------------


def lossless_codes(data, h, instances, graph_type=None):
	"""L(D|H) with attachments and with port labels, and their difference."""
	a = compressed_length(data, h, instances, Mode.LOSSLESS, graph_type)
	p = compressed_length(data, h, instances, Mode.LOSSLESS_PORTS, graph_type)
	return a, p, p - a, f"{(p - a) / data.num_edges():.2f}"


def ports() -> None:
	header("8. Attachments versus port labels")
	print("L(D|H) of the two lossless codes on the graphs of the experiments above,")
	print("and the difference per edge of the data.")
	examples = Path(__file__).parents[1] / "examples"
	m = read_graph(examples / "compression-data" / "compression-data.itgm")
	m_pattern = read_graph(
		examples / "compression-pattern" / "compression-pattern.itgm"
	)
	thesis = [
		Instance([0, 1, 2, 3], [1, 2, 3, 4]),
		Instance([7, 8, 9, 10], [10, 11, 12, 13]),
	]
	rows = [("M, M' (the example)", *lossless_codes(m, m_pattern, thesis))]
	data, blocks, cliques_edges = k4_ring()
	for name in K4_PATTERNS:
		h, instances = k4_pattern(name, blocks, cliques_edges)
		rows.append((f"K4 ring, {name}", *lossless_codes(data, h, instances)))
	for p in (2, 4, 8):
		rows.append((f"planted paths, p = {p}", *lossless_codes(*planted_paths(p))))
	table(
		rows, ("data, pattern", "attachments", "port labels", "difference", "per edge")
	)

	print()
	print("Port labels make every edge of a part multi-labeled, so edges far from")
	print("any instance pay too. The planted paths with p = 4, with more random")
	print("edges added away from the instances:")
	rows = []
	for extra in (0, 200, 400, 800):
		data, h, instances = planted_paths(4)
		inside = {v for inst in instances for v in inst.vertices}
		b = builder(data.num_vertices + 100)
		for e in data.edges:
			b.add_edge(e.vertices)
		rng = random.Random(extra)
		used = {tuple(sorted(e.vertices)) for e in data.edges}
		target = data.num_edges() + extra
		while b.num_edges < target:
			u, v = sorted(rng.sample(range(data.num_vertices + 100), 2))
			if (u, v) not in used and u not in inside and v not in inside:
				used.add((u, v))
				b.add_edge([u, v])
		bigger = b.build()
		rows.append((bigger.num_edges(), *lossless_codes(bigger, h, instances)[:3]))
	table(rows, ("edges", "attachments", "port labels", "difference"))

	print()
	print("Port labels need a bridge vertex when an edge joins two instances at")
	print("different pattern vertices, so L(D|H) depends on how each instance is")
	print("mapped onto the pattern. 10 paths a-b-c joined in a chain, each c to")
	print("the next a, plus a leaf at every b. 'forward': every path mapped")
	print("a, b, c -> x, y, z, so every link joins z to x. 'alternating': every")
	print("other path mapped backward, so links join z to z or x to x.")
	rows = []
	for variant in ("forward", "alternating"):
		b = GraphBuilder()
		instances = []
		previous = None
		for i in range(10):
			a, b_, c = b.add_vertices(3)
			es = [b.add_edge([a, b_]), b.add_edge([b_, c])]
			b.add_edge([b_, b.add_vertex()])
			if previous is not None:
				b.add_edge([previous, a])
			previous = c
			if variant == "alternating" and i % 2:
				instances.append(Instance([c, b_, a], es[::-1]))
			else:
				instances.append(Instance([a, b_, c], es))
		data = b.build()
		h = Graph(3, [UndirectedEdge({0, 1}), UndirectedEdge({1, 2})])
		rows.append((variant, *lossless_codes(data, h, instances)[:2]))
	table(rows, ("mapping", "attachments", "port labels"))


# -- 9. The header --------------------------------------------------------------------


def declared_type_lossless() -> None:
	header("9. Lossless scores do not depend on the declared type")
	print("The planted paths with p = 8, compressed by the whole paths, their halves")
	print("or their quarters, with the data declared as more general types. The")
	print("change of type adds the same number of bits to every pattern.")
	data, _, paths = planted_paths(8)
	simple = data.minimal_type()
	multi = Labeling.MULTI
	types = {
		"simple": simple,
		"loops": replace(simple, loops=True),
		"hyperedges": replace(simple, hyper=True),
		"multi-labeled": replace(
			simple, vertex_labeling=multi, undirected_labeling=multi
		),
	}
	cases = []
	for p in (2, 4, 8):
		h = Graph(p, [UndirectedEdge({i, i + 1}) for i in range(p - 1)])
		instances = [
			Instance(path.vertices[a : a + p], path.edges[a : a + p - 1])
			for path in paths
			for a in range(0, 8, p)
		]
		cases.append((p, h, instances))
	for mode in (Mode.LOSSLESS, Mode.LOSSLESS_PORTS):
		print()
		print(f"{mode.value}:")
		rows = []
		for p, h, instances in cases:
			totals = [
				mdl_score(data.as_type(t), h.as_type(t), instances, mode, t).total
				for t in types.values()
			]
			rows.append((f"path, p = {p}", len(instances), *totals))
		table(rows, ("pattern", "instances", *types))

	print()
	print("Without the header, attachments would have to allow every set that the")
	print("declared type allows. 'if hyper' declares the data as a hypergraph: an end")
	print("then chooses among all 2^p - 1 sets of pattern vertices, not p of them.")
	rows = []
	for p, h, instances in cases:
		total = mdl_score(data, h, instances, Mode.LOSSLESS, simple).total
		ends = sum(
			len(data.edges[e].vertices & set(inst.vertices)) == 1
			for inst in instances
			for e in {e for v in inst.vertices for e in data.incident_edges(v)}
		)
		loops = sum(
			len(data.edges[e].vertices & set(inst.vertices)) == 2
			for inst in instances
			for e in {e for v in inst.vertices for e in data.incident_edges(v)}
			- set(inst.edges)
		)
		bits = []
		for t in (simple, types["hyperedges"]):
			scheme = Scheme.of(h, t, data.alphabets)
			per = [
				(choices(p, *end_sizes(scheme, Part.UNDIRECTED, size)) - 1).bit_length()
				for size in (2, 1)
			]
			bits.append((ends * per[0] + loops * per[1], per[0]))
		(now, a), (then, c) = bits
		rows.append((f"path, p = {p}", ends, a, c, total, total + then - now))
	table(
		rows,
		("pattern", "ends", "bits/end", "if hyper", "total", "total if hyper"),
	)


# -- 10. Choosing the instances -------------------------------------------------------


def hub_graph(n: int, seed: int) -> Graph:
	"""A graph with a few vertices of high degree: each new vertex joins up to
	three earlier ones, chosen in proportion to their degrees."""
	rng = random.Random(seed)
	pairs, ends = set(), [0, 1]
	for v in range(2, n):
		for u in sorted({rng.choice(ends) for _ in range(3)}):
			pairs.add((u, v))
			ends += [u, v]
	return Graph(n, [UndirectedEdge(pair) for pair in sorted(pairs)])


def even_graph(n: int, seed: int) -> Graph:
	"""A graph whose vertices all have similar degrees: a ring in which each vertex
	is joined to the next two, with a tenth of the edges moved at random."""
	rng = random.Random(seed)
	pairs = set()
	for v in range(n):
		for step in (1, 2):
			u = rng.randrange(n) if rng.random() < 0.1 else (v + step) % n
			if u != v:
				pairs.add((min(u, v), max(u, v)))
	return Graph(n, [UndirectedEdge(pair) for pair in sorted(pairs)])


def triangles(g: Graph) -> list[Instance]:
	"""Every triangle of a simple graph, in order of its vertices."""
	at = {tuple(sorted(e.vertices)): j for j, e in enumerate(g.edges)}
	return [
		Instance([a, b, c], [at[a, b], at[b, c], at[a, c]])
		for a, b in sorted(at)
		for c in range(b + 1, g.num_vertices)
		if (a, c) in at and (b, c) in at
	]


def selection() -> None:
	header("10. Choosing the instances: shortest length or most instances")
	print("Triangles in graphs with a few hubs and in graphs with even degrees.")
	print("Each cell is the number of instances chosen and L(D|H). 'none' compresses")
	print("by no instance and 'found' takes triangles in vertex order, skipping")
	print("overlaps. 'largest' is the shortest of the sets with the most instances.")
	h = Graph(3, [UndirectedEdge(pair) for pair in ((0, 1), (1, 2), (0, 2))])
	rows = []
	for name, make, n, seed in (
		("hubs", hub_graph, 100, 0),
		("hubs", hub_graph, 100, 2),
		("hubs", hub_graph, 300, 0),
		("hubs", hub_graph, 300, 1),
		("hubs", hub_graph, 300, 4),
		("even", even_graph, 100, 0),
		("even", even_graph, 300, 0),
		("even", even_graph, 300, 1),
	):
		data = make(n, seed)
		candidates = triangles(data)
		used: set[int] = set()
		found = []
		for x in candidates:
			if used.isdisjoint(x.vertices):
				used.update(x.vertices)
				found.append(x)
		cells = [
			compressed_length(data, h, []),
			f"{len(found)}: {compressed_length(data, h, found)}",
		]
		for method in ("greedy", "swaps", "exact"):
			s = select_instances(data, h, candidates, method=method)
			cells.append(f"{len(s.instances)}: {s.length}")
		s = select_instances(data, h, candidates, method="exact", objective="size")
		cells.append(f"{len(s.instances)}: {s.length}")
		rows.append((name, n, len(candidates), *cells))
	table(
		rows,
		(
			"graph",
			"vertices",
			"triangles",
			"none",
			"found",
			"greedy",
			"swaps",
			"exact",
			"largest",
		),
	)


# -- 11. Collections: every graph compressed, a flag for each, or a list ---------------


def molecule(rng: random.Random, ring: bool, labels: int) -> Graph:
	"""A random labeled tree on 14 to 22 vertices, which grows from a ring of six
	vertices labeled 0 if asked. Most vertices are labeled 0."""
	n = rng.randint(14, 22)
	vertices, edges = [0], []
	if ring:
		vertices = [0] * 6
		edges = [UndirectedEdge({i, (i + 1) % 6}, 1) for i in range(6)]
	while len(vertices) < n:
		v = len(vertices)
		label = rng.randrange(1, labels) if rng.random() < 0.3 else 0
		vertices.append(label)
		edges.append(UndirectedEdge({rng.randrange(v), v}, 0))
	return Graph(n, edges, vertices, Alphabets(labels, 2, 0))


def collections() -> None:
	header("11. Collections: every graph compressed, a flag for each, or a list")
	count = 1000
	print(f"Collections of {count} random trees, of which a share grows from a ring of")
	print("six vertices, compressed by the ring in lossless mode. Bits saved,")
	print("L(D) - L(H) - L(D|H), when every graph is compressed, when a bit for each")
	print("graph says whether it is compressed, and when a list does. 'extra' is what")
	print("compressing a graph without the ring costs on average.")
	rows = []
	for labels in (4, 5):
		rng = random.Random(labels)
		edges = [UndirectedEdge({i, (i + 1) % 6}, 1) for i in range(6)]
		h = Graph(6, edges, [0] * 6, Alphabets(labels, 2, 0))
		without = [molecule(rng, False, labels) for _ in range(count)]
		having = [molecule(rng, True, labels) for _ in range(count)]
		t = Dataset(without + having).minimal_type()
		h_bits = GraphCode(t, h.alphabets).length(h)
		for share in (0, 1, 2, 5, 10, 25, 50, 90, 100):
			k = count * share // 100
			data = having[:k] + without[k:]
			found = find_in_collection(data, h)
			s = select_in_collection(data, h, found, graph_type=t)
			nothing = collection_length(data, h, [()] * count, (), graph_type=t)
			plain = nothing - list_length(count, 0)
			best = [
				select_instances(g, h, x, graph_type=t).length
				for g, x in zip(data, found, strict=True)
			]
			each = [GraphCode(t, g.alphabets).length(g) for g in data]
			flags = count + sum(map(min, best, each))
			extra = [b - p for b, p, x in zip(best, each, found, strict=True) if not x]
			rows.append(
				(
					labels,
					f"{share}%",
					len(s.compressed),
					*(plain - h_bits - x for x in (sum(best), flags, s.length)),
					f"{sum(extra) / len(extra):.1f}" if extra else "",
				)
			)
	table(rows, ("labels", "share", "listed", "every", "flags", "list", "extra"))


def main() -> None:
	print("MDL scores L(H) + L(D|H), in bits, unless a table says otherwise.")
	hubs()
	cliques()
	labels()
	hyperedges()
	attachments()
	choice()
	declared_type()
	ports()
	declared_type_lossless()
	selection()
	collections()


if __name__ == "__main__":
	main()

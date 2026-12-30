"""Shared by the tests of itgad: a brute-force search, and random cases."""

from itertools import combinations, permutations, product

from hypothesis import strategies as st

from itgm import DirectedEdge, Graph, Labeling, Part, UndirectedEdge
from tests.strategies import compression_cases


def differ(have, want, multi) -> int:
	return len(want - have) if multi else int(want != have)


def fits(edge, h, f) -> bool:
	"""Whether a data edge lies on the images of a norm edge's ends."""
	if isinstance(h, UndirectedEdge):
		return isinstance(edge, UndirectedEdge) and edge.vertices == {
			f[x] for x in h.vertices
		}
	return (
		isinstance(edge, DirectedEdge)
		and edge.tail == {f[x] for x in h.tail}
		and edge.head == {f[x] for x in h.head}
	)


def in_one_piece(edges) -> bool:
	reached = set(edges[0].all_vertices())
	for _ in edges:
		for e in edges:
			if reached & e.all_vertices():
				reached |= e.all_vertices()
	return all(e.all_vertices() <= reached for e in edges)


def readings(data: Graph, norm: Graph, max_changes: int):
	"""Every way to lay a part of the norm over the data, by trying them all:
	``(vertices, count, what is there, f, g)``."""
	t = data.minimal_type()
	multi = {p: t.labeling(p) is Labeling.MULTI for p in Part}
	q = norm.num_edges()
	for size in range(max(1, q - max_changes), q + 1):
		for kept in combinations(range(q), size):
			edges = [norm.edges[k] for k in kept]
			if not in_one_piece(edges):
				continue
			xs = sorted(set().union(*(e.all_vertices() for e in edges)))
			for vs in permutations(range(data.num_vertices), len(xs)):
				f = dict(zip(xs, vs, strict=True))
				labels = sum(
					differ(
						data.vertex_labels[f[x]],
						norm.vertex_labels[x],
						multi[Part.VERTEX],
					)
					for x in xs
				)
				if q - size + labels > max_changes:
					continue
				choices = [
					[i for i, e in enumerate(data.edges) if fits(e, h, f)]
					for h in edges
				]
				for g in product(*choices):
					if len(set(g)) < len(g):
						continue
					changes = labels + sum(
						differ(data.edges[i].labels, h.labels, multi[h.part])
						for i, h in zip(g, edges, strict=True)
					)
					if q - size + changes <= max_changes:
						count = q - size + changes + norm.num_vertices - len(xs)
						yield (
							frozenset(vs),
							count,
							there(data, norm, f, dict(zip(kept, g, strict=True))),
							f,
							dict(zip(kept, g, strict=True)),
						)


def there(data: Graph, norm: Graph, f: dict, g: dict) -> Graph:
	"""What is there of the norm. A label beyond the alphabet marks an element that has
	lost all of its labels."""
	t = data.minimal_type()

	def left(have, want, part):
		if t.labeling(part) is Labeling.MULTI:
			return have & want or {100}
		return have

	new = {x: i for i, x in enumerate(sorted(f))}
	edges = []
	for k, i in g.items():
		h = norm.edges[k]
		labels = left(data.edges[i].labels, h.labels, h.part)
		if isinstance(h, UndirectedEdge):
			edges.append(UndirectedEdge({new[x] for x in h.vertices}, labels))
		else:
			tail, head = {new[x] for x in h.tail}, {new[x] for x in h.head}
			edges.append(DirectedEdge(tail, head, labels))
	vertex_labels = [
		left(data.vertex_labels[f[x]], norm.vertex_labels[x], Part.VERTEX)
		for x in sorted(f)
	]
	return Graph(len(new), edges, vertex_labels)


def brute_force(data: Graph, norm: Graph, max_changes: int, overlap: bool):
	"""The exact places, and ``{place: ((count, missing edges), [what may be there])}``
	for the near matches, as itgad defines them."""
	exact, best = set(), {}
	for place, count, graph, _, g in readings(data, norm, max_changes):
		if count == 0:
			exact.add(place)
			continue
		count = (count, norm.num_edges() - len(g))
		if place not in best or count < best[place][0]:
			best[place] = (count, [graph])
		elif count == best[place][0]:
			best[place][1].append(graph)
	covered = set().union(*exact)
	if overlap:
		order = [(0, -len(s), s) for s in exact]
	else:
		order = []
		best = {s: b for s, b in best.items() if not s & covered}
	order += [(b[0][0], -len(s), s) for s, b in best.items()]
	kept = []
	for _, _, s in sorted(order, key=lambda item: item[:2]):
		if not any(s <= other or other <= s for other in kept):
			kept.append(s)
	return exact, {s: best[s] for s in kept if s in best and s not in exact}


@st.composite
def cases(draw, **options):
	"""A small data graph and a connected norm with an edge, often with instances."""
	options = {"max_instances": 2, "max_extra_vertices": 2, **options}
	data, norm, _ = draw(
		compression_cases(**options).filter(
			lambda c: (
				c[1].num_edges()
				and in_one_piece(c[1].edges)
				and set().union(*(e.all_vertices() for e in c[1].edges))
				== set(range(c[1].num_vertices))
			)
		)
	)
	return data, norm

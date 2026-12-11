"""Canonical forms of a graph: the vertex and edge order its codeword uses.

Any canonical form gives a valid code, and codeword lengths never depend on it.
Two are provided, chosen with ``CodeConfig.canonical_form``:

``"refined"`` (the default)
    An individualization-refinement search in the style of nauty. Vertices and
    edges are coloured by colour refinement on the incidence structure; when the
    vertex colours are not all distinct, each vertex of the first non-singleton
    colour class is tried in turn, and the search recurses. Every leaf gives an
    ordered graph, and the leaf with the smallest certificate wins. Automorphisms
    found along the way prune the search. Fast on most graphs, exponential only
    on rare hard cases.

``"lexmin"``
    The thesis's canonical form: the order that minimizes, in this priority,

    1. the incidence matrix, compared row by row (rows are vertices, columns are
       undirected edges and then directed edges), with cells ordered
       ``-1 < 0 < +1 < +-1``. A cell is ``+1`` when the vertex is in an
       undirected edge or a directed edge's head, ``-1`` when it is in a directed
       edge's tail, and ``+-1`` when it is in both (a directed loop);
    2. the sequence of vertex label sets;
    3. the sequence of undirected edge label sets;
    4. the sequence of directed edge label sets.

    It reproduces every worked example in the thesis's Chapter 6, but finding it
    is expensive: the search below is exponential on graphs with many vertices
    that look alike (such as many leaves), so use it only on small graphs.

    For a fixed row order the smallest matrix sorts the columns by their column
    vectors, so only row orders are searched. Rows are chosen one at a time; the
    columns already seen fall into groups with equal entries, a candidate's next
    row is its entries sorted inside each group, and only candidates giving the
    smallest row survive. Twin vertices (equal rows) and states with the same
    remaining vertices and column groups are merged.

A label set compares by size, then by its sorted labels.
"""

from __future__ import annotations

from itgm.errors import CodeError
from itgm.graphs.edges import DirectedEdge, UndirectedEdge
from itgm.graphs.graph import Graph

#: The canonical forms that ``CodeConfig.canonical_form`` accepts.
CANONICAL_FORMS = ("refined", "lexmin")

# Cell symbols, in the lexmin order.
MINUS, ZERO, PLUS, BOTH = 0, 1, 2, 3

Order = tuple[tuple[int, ...], tuple[int, ...]]


def label_key(labels: frozenset[int]) -> tuple[int, tuple[int, ...]]:
	"""The sort key of a label set: its size, then its sorted labels."""
	return (len(labels), tuple(sorted(labels)))


def _cells(g: Graph) -> list[dict[int, int]]:
	"""For each vertex, its non-zero cells by edge index."""
	rows: list[dict[int, int]] = [{} for _ in range(g.num_vertices)]
	for e, edge in enumerate(g.edges):
		if isinstance(edge, UndirectedEdge):
			for v in edge.vertices:
				rows[v][e] = PLUS
		else:
			for v in edge.head:
				rows[v][e] = PLUS
			for v in edge.tail:
				rows[v][e] = BOTH if v in edge.head else MINUS
	return rows


def order_key(g: Graph, vertex_order, edge_order) -> tuple:
	"""The lexmin comparison key of one vertex and edge order (smaller is better)."""
	rows = _cells(g)
	matrix = tuple(rows[v].get(e, ZERO) for v in vertex_order for e in edge_order)
	vlabels = tuple(label_key(g.vertex_labels[v]) for v in vertex_order)
	ulabels = tuple(
		label_key(g.edges[e].labels)
		for e in edge_order
		if isinstance(g.edges[e], UndirectedEdge)
	)
	dlabels = tuple(
		label_key(g.edges[e].labels)
		for e in edge_order
		if isinstance(g.edges[e], DirectedEdge)
	)
	return (matrix, vlabels, ulabels, dlabels)


def lexmin_order(g: Graph) -> tuple[tuple[int, ...], tuple[int, ...]]:
	"""The ``(vertex order, edge order)`` with the smallest :func:`order_key`."""
	rows = _cells(g)
	n = g.num_vertices
	vkey = [label_key(s) for s in g.vertex_labels]
	ekey = [label_key(e.labels) for e in g.edges]

	# Twin vertices (identical rows) are interchangeable; see the search below.
	twin_class = {}
	for v in range(n):
		twin_class[v] = tuple(sorted(rows[v].items()))

	initial = [g.undirected_edges(), g.directed_edges()]
	groups0 = tuple(tuple(grp) for grp in initial if grp)
	# A state: (prefix of vertices, remaining vertices, column groups).
	states = [((), frozenset(range(n)), groups0)]
	for _ in range(n):
		best_row = None
		next_states: dict[tuple, tuple] = {}
		for prefix, remaining, groups in states:
			# One representative per twin class among the remaining vertices.
			reps: dict[tuple, int] = {}
			for v in remaining:
				c = twin_class[v]
				w = reps.get(c)
				if w is None or (vkey[v], v) < (vkey[w], w):
					reps[c] = v
			for v in reps.values():
				row_v = rows[v]
				row = []
				new_groups = []
				for grp in groups:
					by_symbol: dict[int, list[int]] = {}
					for e in grp:
						by_symbol.setdefault(row_v.get(e, ZERO), []).append(e)
					for symbol in sorted(by_symbol):
						members = by_symbol[symbol]
						row.extend([symbol] * len(members))
						new_groups.append(tuple(members))
				row = tuple(row)
				if best_row is not None and row > best_row:
					continue
				if best_row is None or row < best_row:
					best_row = row
					next_states = {}
				new_prefix = (*prefix, v)
				new_remaining = remaining - {v}
				sig = (new_remaining, tuple(frozenset(grp) for grp in new_groups))
				old = next_states.get(sig)
				if old is None or [vkey[u] for u in new_prefix] < [
					vkey[u] for u in old[0]
				]:
					next_states[sig] = (new_prefix, new_remaining, tuple(new_groups))
		states = list(next_states.values())

	best = None
	for prefix, _remaining, groups in states:
		edge_order = []
		for grp in groups:
			edge_order.extend(sorted(grp, key=lambda e: (ekey[e], e)))
		key = (
			[vkey[v] for v in prefix],
			[ekey[e] for e in edge_order if isinstance(g.edges[e], UndirectedEdge)],
			[ekey[e] for e in edge_order if isinstance(g.edges[e], DirectedEdge)],
		)
		if best is None or key < best[0]:
			best = (key, prefix, tuple(edge_order))
	assert best is not None
	return best[1], best[2]


# -- refined ----------------------------------------------------------------------


class _Refined:
	"""Individualization-refinement search for the ``"refined"`` canonical form."""

	def __init__(self, g: Graph) -> None:
		self.g = g
		n = self.n = g.num_vertices
		rows = _cells(g)
		# Nodes 0 .. n-1 are vertices, n .. n+E-1 are edges.
		self.adj: list[tuple[tuple[int, int], ...]] = [
			tuple(sorted((n + e, rel) for e, rel in rows[v].items())) for v in range(n)
		]
		edge_adj: list[list[tuple[int, int]]] = [[] for _ in g.edges]
		for v in range(n):
			for e, rel in rows[v].items():
				edge_adj[e].append((v, rel))
		self.adj.extend(tuple(sorted(a)) for a in edge_adj)
		self.kind = [0 if isinstance(e, UndirectedEdge) else 1 for e in g.edges]
		self.vkey = [label_key(s) for s in g.vertex_labels]
		self.ekey = [label_key(e.labels) for e in g.edges]
		keys = [(0, k) for k in self.vkey] + [
			(1 + k, lk) for k, lk in zip(self.kind, self.ekey, strict=True)
		]
		self.best: tuple | None = None
		self.automorphisms: list[tuple[int, ...]] = []
		self.root = self._refine(self._rank(keys))

	@staticmethod
	def _rank(keys: list) -> list[int]:
		order = {k: i for i, k in enumerate(sorted(set(keys)))}
		return [order[k] for k in keys]

	def _refine(self, colors: list[int]) -> list[int]:
		count = len(set(colors))
		while True:
			sigs = [
				(colors[x], tuple(sorted((rel, colors[y]) for y, rel in self.adj[x])))
				for x in range(len(colors))
			]
			colors = self._rank(sigs)
			new_count = len(set(colors))
			if new_count == count:
				return colors
			count = new_count

	def _leaf(self, colors: list[int]) -> None:
		n = self.n
		vorder = sorted(range(n), key=lambda v: colors[v])
		row = {v: i for i, v in enumerate(vorder)}
		cols = sorted(
			range(len(self.g.edges)),
			key=lambda e: (
				self.kind[e],
				tuple(sorted((row[v], rel) for v, rel in self.adj[n + e])),
				self.ekey[e],
				e,
			),
		)
		cert = (
			tuple(
				(
					self.kind[e],
					tuple(sorted((row[v], rel) for v, rel in self.adj[n + e])),
				)
				for e in cols
			),
			tuple(self.vkey[v] for v in vorder),
			tuple(self.ekey[e] for e in cols),
		)
		if self.best is None or cert < self.best[0]:
			self.best = (cert, tuple(vorder), tuple(cols))
		elif cert == self.best[0]:
			# vorder[i] -> best[i] is an automorphism.
			perm = [0] * n
			for v, w in zip(vorder, self.best[1], strict=True):
				perm[v] = w
			self.automorphisms.append(tuple(perm))

	def _orbit_root(self, fixed: tuple[int, ...]):
		parent = list(range(self.n))

		def find(x: int) -> int:
			while parent[x] != x:
				parent[x] = parent[parent[x]]
				x = parent[x]
			return x

		for perm in self.automorphisms:
			if all(perm[v] == v for v in fixed):
				for v, w in enumerate(perm):
					a, b = find(v), find(w)
					if a != b:
						parent[a] = b
		return find

	def search(self, colors: list[int], prefix: tuple[int, ...]) -> None:
		n = self.n
		cells: dict[int, list[int]] = {}
		for v in range(n):
			cells.setdefault(colors[v], []).append(v)
		target = None
		for c in sorted(cells):
			if len(cells[c]) > 1:
				target = cells[c]
				break
		if target is None:
			self._leaf(colors)
			return
		explored: list[int] = []
		twins: set[tuple] = set()
		for w in target:
			if self.adj[w] in twins:
				continue
			if explored:
				find = self._orbit_root(prefix)
				roots = {find(v) for v in explored}
				if find(w) in roots:
					continue
			child = [2 * c + 1 for c in colors]
			child[w] = 2 * colors[w]
			self.search(self._refine(self._rank(child)), (*prefix, w))
			explored.append(w)
			twins.add(self.adj[w])

	def run(self) -> tuple[tuple, tuple[int, ...], tuple[int, ...]]:
		self.search(self.root, ())
		assert self.best is not None
		return self.best


def refined_order(g: Graph) -> Order:
	"""The ``(vertex order, edge order)`` of the ``"refined"`` canonical form."""
	_cert, vorder, eorder = _Refined(g).run()
	return vorder, eorder


def canonical_order(g: Graph, form: str = "refined") -> Order:
	"""The canonical ``(vertex order, edge order)`` of ``g``.

	``vertex order[i]`` is the vertex in row ``i`` and ``edge order[j]`` the edge
	in column ``j``; undirected edges come first. ``form`` is ``"refined"`` or
	``"lexmin"`` (see the module docstring).
	"""
	if form == "refined":
		return refined_order(g)
	if form == "lexmin":
		return lexmin_order(g)
	raise CodeError(
		f"unknown canonical form {form!r}; expected one of {CANONICAL_FORMS}"
	)


def relabel(g: Graph, vertex_order, edge_order) -> Graph:
	"""``g`` with vertex ``vertex_order[i]`` renamed ``i``, edges in ``edge_order``."""
	new = {v: i for i, v in enumerate(vertex_order)}
	edges = []
	for e in edge_order:
		edge = g.edges[e]
		if isinstance(edge, UndirectedEdge):
			edges.append(UndirectedEdge({new[v] for v in edge.vertices}, edge.labels))
		else:
			edges.append(
				DirectedEdge(
					{new[v] for v in edge.tail},
					{new[v] for v in edge.head},
					edge.labels,
				)
			)
	vlabels = [g.vertex_labels[v] for v in vertex_order]
	return Graph(g.num_vertices, edges, vlabels, g.alphabets)


def canonical_graph(g: Graph, form: str = "refined") -> Graph:
	"""The canonical form of ``g``: vertices renumbered, edges in column order."""
	return relabel(g, *canonical_order(g, form))


def is_isomorphic(g: Graph, h: Graph) -> bool:
	"""Whether ``g`` and ``h`` are isomorphic, labels included.

	Alphabet sizes are ignored; only the labels that are used must match.
	"""
	if (
		g.num_vertices != h.num_vertices
		or len(g.edges) != len(h.edges)
		or len(g.undirected_edges()) != len(h.undirected_edges())
	):
		return False
	return _Refined(g).run()[0] == _Refined(h).run()[0]

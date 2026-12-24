"""Canonical forms of a graph: the vertex and edge order its codeword uses.

Any canonical form gives a valid code, and codeword lengths never depend on it.
Two are provided, chosen with ``CodeConfig.canonical_form``:

``"refined"`` (the default)
    An individualization-refinement search in the style of nauty, run on each
    connected component. Vertices and edges start in cells by their labels and
    are split by counting neighbors in splitter cells until the partition is
    equitable; while a cell of vertices has more than one member, each of them
    is tried in turn as a cell of its own, and the search recurses. Every leaf
    gives an ordered component, and the leaf with the smallest certificate wins.
    Automorphisms found along the way prune the search. The components are
    then ordered by their certificates. Fast on almost all graphs, exponential
    only on rare hard cases. ``docs/theory/encoding.md`` states it exactly.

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

from itgm import _backend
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

# A node's count of neighbors in a splitter cell, one 32-bit field per symbol, so
# that keys compare as (BOTH count, PLUS count, MINUS count).
_WEIGHT = {MINUS: 1, PLUS: 1 << 32, BOTH: 1 << 64}


class _Refined:
	"""Individualization-refinement search on one connected component.

	Nodes ``0 .. n-1`` are the vertices and ``n .. n+E-1`` the edges. A partition
	is an ordered list of cells kept as three arrays: ``lab`` lists the nodes cell
	by cell, ``cell[x]`` is the start of ``x``'s cell in ``lab`` and ``end[s]`` the
	end of the cell starting at ``s``. A node's color is the start of its cell.
	"""

	def __init__(
		self,
		vkey: list[tuple],
		kind: list[int],
		ekey: list[tuple],
		columns: list[list[tuple[int, int]]],
	) -> None:
		n = self.n = len(vkey)
		self.vkey, self.kind, self.ekey = vkey, kind, ekey
		self.columns = [sorted(col) for col in columns]
		size = n + len(kind)
		adj: list[list[tuple[int, int]]] = [[] for _ in range(size)]
		for e, col in enumerate(self.columns):
			for v, rel in col:
				adj[v].append((n + e, _WEIGHT[rel]))
				adj[n + e].append((v, _WEIGHT[rel]))
		self.adj = [tuple(sorted(a)) for a in adj]
		self.best: tuple | None = None
		self.automorphisms: list[list[int]] = []
		self.twins: set[tuple[int, int]] = set()
		"""Pairs of vertices in exactly the same edges, which can be swapped."""

		keys = [(0, k) for k in vkey] + [
			(1 + k, lk) for k, lk in zip(kind, ekey, strict=True)
		]
		lab = sorted(range(size), key=lambda x: keys[x])
		cell = [0] * size
		end = [0] * size
		queue = []
		s = 0
		for i in range(1, size + 1):
			if i == size or keys[lab[i]] != keys[lab[s]]:
				for x in lab[s:i]:
					cell[x] = s
				end[s] = i
				queue.append(s)
				s = i
		self.root = (lab, cell, end)
		self._refine(lab, cell, end, queue)

	def _refine(self, lab: list[int], cell: list[int], end: list[int], queue) -> None:
		"""Refine the partition in place until it is equitable.

		Each splitter cell, taken first in, first out, splits every cell by its
		members' counts of neighbors in the splitter. The fragments go in order of
		their counts; all of them join the queue if the split cell was waiting
		there, and all but the first largest otherwise.
		"""
		adj = self.adj
		pending = set(queue)
		head = 0
		while head < len(queue):
			s = queue[head]
			head += 1
			pending.discard(s)
			count: dict[int, int] = {}
			for x in lab[s : end[s]]:
				for y, w in adj[x]:
					count[y] = count.get(y, 0) + w
			touched = sorted({cell[y] for y in count})
			for c in touched:
				e = end[c]
				members = lab[c:e]
				first = count.get(members[0], 0)
				if all(count.get(x, 0) == first for x in members):
					continue
				members.sort(key=lambda x: count.get(x, 0))
				lab[c:e] = members
				starts = []
				i = c
				for j in range(c + 1, e + 1):
					if j == e or count.get(members[j - c], 0) != count.get(
						members[i - c], 0
					):
						for x in members[i - c : j - c]:
							cell[x] = i
						end[i] = j
						starts.append(i)
						i = j
				if c in pending:
					add = starts[1:]
				else:
					largest = max(starts, key=lambda t: (end[t] - t, -t))
					add = [t for t in starts if t != largest]
				queue.extend(add)
				pending.update(add)

	def _leaf(self, lab: list[int]) -> None:
		n = self.n
		vorder = lab[:n]
		row = [0] * n
		for i, v in enumerate(vorder):
			row[v] = i
		cols = [tuple(sorted((row[v], rel) for v, rel in col)) for col in self.columns]
		eorder = sorted(
			range(len(cols)),
			key=lambda e: (self.kind[e], cols[e], self.ekey[e], e),
		)
		cert = (
			tuple((self.kind[e], cols[e]) for e in eorder),
			tuple(self.vkey[v] for v in vorder),
			tuple(self.ekey[e] for e in eorder),
		)
		if self.best is None or cert < self.best[0]:
			self.best = (cert, vorder, eorder)
		elif cert == self.best[0]:
			# vorder[i] -> best[i] is an automorphism.
			perm = [0] * n
			for v, w in zip(vorder, self.best[1], strict=True):
				perm[v] = w
			self.automorphisms.append(perm)

	def _orbits(self, prefix: list[int]) -> list[int]:
		"""The orbit roots under the automorphisms found that fix ``prefix``."""
		parent = list(range(self.n))

		def find(x: int) -> int:
			while parent[x] != x:
				parent[x] = parent[parent[x]]
				x = parent[x]
			return x

		for perm in self.automorphisms:
			if all(perm[v] == v for v in prefix):
				for v, w in enumerate(perm):
					a, b = find(v), find(w)
					if a != b:
						parent[a] = b
		return [find(v) for v in range(self.n)]

	def _target(self, lab: list[int], end: list[int]) -> list[int] | None:
		"""The vertices of the first vertex cell with more than one member."""
		s = 0
		while s < self.n:
			if end[s] - s > 1:
				return sorted(lab[s : end[s]])
			s = end[s]
		return None

	def run(self) -> tuple[tuple, list[int], list[int]]:
		"""Search the tree; returns the best leaf's (certificate, vertex order,
		edge order). The search keeps its own stack, so deep trees are fine."""
		# A frame: partition, prefix, target cell, next index, explored, twins
		# (the explored vertices by their neighbors),
		# and the orbit roots with the number of automorphisms they were built from.
		stack: list[list] = []

		def enter(part, prefix) -> None:
			target = self._target(part[0], part[2])
			if target is None:
				self._leaf(part[0])
			else:
				stack.append([part, prefix, target, 0, [], {}, None, -1])

		enter(self.root, [])
		while stack:
			frame = stack[-1]
			part, prefix, target, i, explored, twins = frame[:6]
			if i == len(target):
				stack.pop()
				continue
			frame[3] = i + 1
			w = target[i]
			if self.adj[w] in twins:
				self.twins.add((twins[self.adj[w]], w))
				continue
			if explored:
				if frame[7] != len(self.automorphisms):
					frame[6] = self._orbits(prefix)
					frame[7] = len(self.automorphisms)
				roots = frame[6]
				if any(roots[v] == roots[w] for v in explored):
					continue
			explored.append(w)
			twins[self.adj[w]] = w
			lab, cell, end = part[0][:], part[1][:], part[2][:]
			c = cell[w]
			j = lab.index(w, c, end[c])
			lab[c], lab[j] = lab[j], lab[c]
			cell[w] = c
			if end[c] > c + 1:
				for x in lab[c + 1 : end[c]]:
					cell[x] = c + 1
				end[c + 1] = end[c]
			end[c] = c + 1
			self._refine(lab, cell, end, [c])
			enter((lab, cell, end), [*prefix, w])
		assert self.best is not None
		return self.best


class _Elements:
	"""A graph's vertices and edges as the refined search takes them."""

	def __init__(self, g: Graph) -> None:
		rows = _cells(g)
		self.columns: list[list[tuple[int, int]]] = [[] for _ in g.edges]
		for v in range(g.num_vertices):
			for e, rel in rows[v].items():
				self.columns[e].append((v, rel))
		self.kind = [0 if isinstance(e, UndirectedEdge) else 1 for e in g.edges]
		self.vkey = [label_key(s) for s in g.vertex_labels]
		self.ekey = [label_key(e.labels) for e in g.edges]


def _search_components(g: Graph, x: _Elements) -> list[tuple]:
	"""The finished search of each connected component, ordered by certificate (ties
	by smallest vertex): (certificate, vertex order, vertices, search). The search
	numbers the component's vertices by their place in ``vertices``."""
	n = g.num_vertices
	columns, kind, vkey, ekey = x.columns, x.kind, x.vkey, x.ekey
	parent = list(range(n))

	def find(x: int) -> int:
		while parent[x] != x:
			parent[x] = parent[parent[x]]
			x = parent[x]
		return x

	for col in columns:
		a = find(col[0][0])
		for v, _rel in col[1:]:
			b = find(v)
			if a != b:
				parent[b] = a
	members: dict[int, tuple[list[int], list[int]]] = {}
	for v in range(n):
		members.setdefault(find(v), ([], []))[0].append(v)
	for e, col in enumerate(columns):
		members[find(col[0][0])][1].append(e)

	comps = []
	for vs, es in members.values():
		local = {v: i for i, v in enumerate(vs)}
		search = _Refined(
			[vkey[v] for v in vs],
			[kind[e] for e in es],
			[ekey[e] for e in es],
			[[(local[v], rel) for v, rel in columns[e]] for e in es],
		)
		cert, vorder, _ = search.run()
		comps.append((cert, [vs[v] for v in vorder], vs, search))
	comps.sort(key=lambda c: c[0])
	return comps


def _refined(g: Graph) -> tuple[tuple, tuple[int, ...], tuple[int, ...]]:
	"""The refined canonical form: (certificate, vertex order, edge order).

	Each connected component gets its own search; the components are ordered by
	their certificates (ties by their smallest vertex), and the edges by their
	columns, as at a leaf.
	"""
	n = g.num_vertices
	x = _Elements(g)
	columns, kind, vkey, ekey = x.columns, x.kind, x.vkey, x.ekey
	comps = _search_components(g, x)

	vorder = [v for comp in comps for v in comp[1]]
	row = [0] * n
	for i, v in enumerate(vorder):
		row[v] = i
	cols = [tuple(sorted((row[v], rel) for v, rel in col)) for col in columns]
	eorder = sorted(range(len(cols)), key=lambda e: (kind[e], cols[e], ekey[e], e))
	cert = (
		tuple((kind[e], cols[e]) for e in eorder),
		tuple(vkey[v] for v in vorder),
		tuple(ekey[e] for e in eorder),
	)
	return cert, tuple(vorder), tuple(eorder)


def automorphism_generators(g: Graph) -> list[tuple[int, ...]]:
	"""Automorphisms of ``g`` that generate all of them, as vertex permutations.

	An automorphism ``a`` sends vertex ``v`` to ``a[v]`` and keeps labels, edge
	kinds, directions and the number of parallel edges. There can be a factorial
	number of them, but few generators: the ones the ``"refined"`` search finds.

	They suffice because the search skips a branch only when an automorphism it
	found maps the branch to one already explored. So for every prefix of the best
	leaf, the vertices that automorphisms fixing the prefix can put next are either
	explored, which gives a leaf equal to the best one and so an automorphism, or
	are reached by the automorphisms found.
	"""
	n = g.num_vertices
	comps = _search_components(g, _Elements(g))
	found = []

	def add(moves: dict[int, int]) -> None:
		found.append(tuple(moves.get(v, v) for v in range(n)))

	for i, (cert, order, vs, search) in enumerate(comps):
		for perm in search.automorphisms:
			add({vs[v]: vs[w] for v, w in enumerate(perm)})
		for v, w in sorted(search.twins):
			add({vs[v]: vs[w], vs[w]: vs[v]})
		if i and comps[i - 1][0] == cert:  # swap two equal components
			pairs = list(zip(comps[i - 1][1], order, strict=True))
			add({v: w for a, b in pairs for v, w in ((a, b), (b, a))})
	return found


def refined_order(g: Graph) -> Order:
	"""The ``(vertex order, edge order)`` of the ``"refined"`` canonical form."""
	_cert, vorder, eorder = _refined(g)
	return vorder, eorder


def _canonical_order(g: Graph, form: str) -> Order:
	"""The pure-Python :func:`canonical_order`."""
	if form == "refined":
		return refined_order(g)
	return lexmin_order(g)


def canonical_order(g: Graph, form: str = "refined") -> Order:
	"""The canonical ``(vertex order, edge order)`` of ``g``.

	``vertex order[i]`` is the vertex in row ``i`` and ``edge order[j]`` the edge
	in column ``j``; undirected edges come first. ``form`` is ``"refined"`` or
	``"lexmin"`` (see the module docstring).
	"""
	if form not in CANONICAL_FORMS:
		raise CodeError(
			f"unknown canonical form {form!r}; expected one of {CANONICAL_FORMS}"
		)
	return _backend.active().canonical_order(g, form)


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
	return _backend.active().is_isomorphic(g, h)

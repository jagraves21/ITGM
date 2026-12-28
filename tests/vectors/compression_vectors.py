"""The shared test vectors of compression (``compression/*.json``), for
``make_vectors``.

Graphs are written as ``.itgm`` text and an instance as ``"vertices : edges"``, as in
an ``.instances`` file, which keeps the files short.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from functools import partial

from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Graph,
	GraphType,
	Labeling,
	LabelMap,
	LabelMaps,
	Part,
	UndirectedEdge,
)
from itgm.codes import COUNT_CODES, INTEGER_CODES, CodeConfig
from itgm.compression import (
	Instance,
	Method,
	Mode,
	Objective,
	collection_score,
	complete_instance,
	compress,
	compressed_label_maps,
	encode_collection,
	encode_compressed,
	find_in_collection,
	find_instances,
	mdl_score,
	select_in_collection,
	select_instances,
)
from itgm.compression.find import count_distinct
from itgm.errors import CompressionError
from itgm.io.native import format_dataset
from tests.itgm.compression import helpers
from tests.vectors.forms import config_name, real, type_json

Case = tuple[Graph, Graph, list[Instance]]


def text(g: Graph) -> str:
	return format_dataset(Dataset(g))


def line(x: Instance) -> str:
	return " ".join(map(str, x.vertices)) + " : " + " ".join(map(str, x.edges))


def lines(instances: Sequence[Instance]) -> list[str]:
	return [line(x) for x in instances]


def error_of(call: Callable, *args, **kwargs) -> str | None:
	try:
		call(*args, **kwargs)
	except CompressionError as exc:
		return str(exc)
	return None


# -- random cases ----------------------------------------------------------------------


def random_case(rng: random.Random, copies: int = 3, extra: int = 7) -> Case:
	"""A data graph built from copies of a pattern, extra vertices and extra edges;
	the pattern; and the copies."""
	labelings = {part: rng.choice(list(Labeling)) for part in Part}
	sizes = {part: rng.randint(1, 3) for part in Part}
	directed_share = rng.choice([0, 0.5, 1])
	hyper, loops = rng.random() < 0.3, rng.random() < 0.3

	def labels(part: Part, base: frozenset[int] | None = None) -> frozenset[int]:
		labeling, size = labelings[part], sizes[part]
		if base is not None:  # a copy, with extra labels if there can be any
			if labeling is Labeling.MULTI and rng.random() < 0.4:
				return base | {rng.randrange(size)}
			return base
		if labeling is Labeling.NONE:
			return frozenset()
		if labeling is Labeling.SINGLE:
			return frozenset({rng.randrange(size)})
		return frozenset(rng.sample(range(size), rng.randint(1, size)))

	def ends(vertices: Sequence[int], most: int) -> set[int]:
		return set(rng.sample(vertices, min(len(vertices), rng.randint(1, most))))

	def edge(vertices: Sequence[int]):
		"""A random edge between these vertices, or ``None``."""
		if rng.random() < directed_share:
			tail = ends(vertices, 2 if hyper else 1)
			head = ends(vertices, 2 if hyper else 1)
			if not loops:
				head -= tail
			return DirectedEdge(tail, head, labels(Part.DIRECTED)) if head else None
		both = ends(vertices, 3 if hyper else 2)
		if len(both) == 1 and not loops:
			return None
		return UndirectedEdge(both, labels(Part.UNDIRECTED))

	def copy(e, f: Sequence[int]):
		if isinstance(e, UndirectedEdge):
			ends = {f[v] for v in e.vertices}
			return UndirectedEdge(ends, labels(Part.UNDIRECTED, e.labels))
		tail, head = {f[v] for v in e.tail}, {f[v] for v in e.head}
		return DirectedEdge(tail, head, labels(Part.DIRECTED, e.labels))

	p = rng.randint(1, 3)
	k = rng.randint(1, copies)
	n = k * p + rng.randint(0, 3)
	alphabets = Alphabets(*(sizes[part] for part in Part))
	made = (edge(range(p)) for _ in range(rng.randint(0, 3)))
	pattern = Graph(
		p,
		[e for e in made if e is not None],
		[labels(Part.VERTEX) for _ in range(p)],
		alphabets,
	)
	where = rng.sample(range(n), n)
	vertex_labels = [labels(Part.VERTEX) for _ in range(n)]
	edges = []
	for i in range(k):
		f = where[i * p : (i + 1) * p]
		for x in range(p):
			vertex_labels[f[x]] = labels(Part.VERTEX, pattern.vertex_labels[x])
		edges += [(copy(e, f), (i, j)) for j, e in enumerate(pattern.edges)]
	for _ in range(rng.randint(0, extra)):
		e = edge(range(n))
		if e is not None:
			edges.append((e, None))
	rng.shuffle(edges)
	place = {origin: at for at, (_, origin) in enumerate(edges)}
	instances = [
		Instance(
			where[i * p : (i + 1) * p],
			[place[i, j] for j in range(pattern.num_edges())],
		)
		for i in range(k)
	]
	return Graph(n, [e for e, _ in edges], vertex_labels, alphabets), pattern, instances


# -- compressing -----------------------------------------------------------------------


def score_json(case: Case, mode: Mode, t: GraphType, config: CodeConfig) -> dict:
	exact = mdl_score(*case, mode, t, config)
	theoretical = mdl_score(*case, mode, t, config, theoretical=True)
	return {
		"score": [exact.pattern, exact.data, exact.uncompressed],
		"theoretical": [
			real(theoretical.pattern),
			real(theoretical.data),
			real(theoretical.uncompressed),
		],
	}


def compression_json(
	case: Case, t: GraphType, config: CodeConfig, maps: LabelMaps | None = None
) -> dict:
	"""What every mode makes of a case."""
	out: dict = {
		"data": text(case[0]),
		"pattern": text(case[1]),
		"instances": lines(case[2]),
		"graph_type": type_json(t),
		"config": config_name(config),
		"modes": {},
	}
	for mode in Mode:
		c = compress(*case, mode, t)
		result = {
			"graph": text(c.graph),
			"graph_type": type_json(c.graph_type),
			"vertex_map": " ".join(map(str, c.vertex_map)),
			"original_order": " ".join(map(str, c.original_order)),
			"bits": str(encode_compressed(c, config)),
			**score_json(case, mode, t, config),
		}
		if maps is not None:
			named = compressed_label_maps(c.scheme, maps)
			result["names"] = {
				part.value: None if m is None else [str(name) for name in m]
				for part in Part
				for m in [named.get(part)]
			}
		out["modes"][mode.value] = result
	return out


def examples() -> dict:
	thesis = (
		helpers.thesis_data(),
		helpers.thesis_pattern(),
		helpers.thesis_instances(),
	)
	names = LabelMaps(LabelMap("αβγ"), LabelMap("ω"), LabelMap("στω"))
	cases: list[tuple[str, Case, LabelMaps | None]] = [("7.4", thesis, names)]
	data, pattern, instances = helpers.choice_example()
	cases += [(f"7.2 {i}", (data, pattern, [x]), None) for i, x in enumerate(instances)]
	data, pattern, instances = helpers.hypergraph_example()
	cases += [(f"7.3 {i}", (data, pattern, [x]), None) for i, x in enumerate(instances)]
	multi = helpers.multi_labeled_example()
	cases.append(("7.5", multi, LabelMaps(vertex=LabelMap("abΛd"))))
	cases.append(("7.4 without instances", (*thesis[:2], []), LabelMaps()))
	configs = (CodeConfig(), CodeConfig(integer_code=INTEGER_CODES[1]))
	return {
		"description": "The worked examples of Chapter 7 of the thesis, compressed in "
		"every mode: the compressed graph and its type, vertex map and original "
		"order, the codeword, and the exact and theoretical MDL scores as [L(H), "
		"L(D|H), L(D)]. Some have label names, and then the compressed graph's names.",
		"cases": [
			{"name": name, **compression_json(case, case[0].minimal_type(), c, maps)}
			for name, case, maps in cases
			for c in configs
		],
	}


def random_graphs() -> dict:
	rng = random.Random(7)
	cases = []
	for i in range(90):
		case = random_case(rng)
		t = GraphType.general() if i % 5 == 4 else case[0].minimal_type()
		view = (case[0].as_type(t), case[1].as_type(t), case[2])
		config = CodeConfig(
			rng.choice(COUNT_CODES), "refined", rng.choice(INTEGER_CODES)
		)
		cases.append(compression_json(view, t, config))
	return {
		"description": "Seeded random graphs of every type, with disjoint instances of "
		"a pattern, compressed in every mode as in examples.json. Every fifth has "
		"the general type.",
		"cases": cases,
	}


# -- finding ---------------------------------------------------------------------------


def instances() -> dict:
	rng = random.Random(8)
	cases = []
	for _ in range(80):
		data, pattern, planted = random_case(rng, extra=10)
		found = find_instances(data, pattern)
		completed = []
		for x in planted:
			given = (data, pattern, x.vertices)
			error = error_of(complete_instance, *given)
			completed.append(error or line(complete_instance(*given)))
		cases.append(
			{
				"data": text(data),
				"pattern": text(pattern),
				"found": lines(found),
				"distinct": count_distinct(found),
				"limit_error": error_of(
					find_instances, data, pattern, limit=len(found) - 1
				),
				"planted": lines(planted),
				"completed": completed,
			}
		)
	return {
		"description": "Every instance of a pattern in seeded random graphs, how many "
		"there are on distinct vertices and edges, and the error with a limit of one "
		"instance less. Each planted instance is completed from its vertices alone, "
		"or that gives an error.",
		"cases": cases,
	}


# -- selecting -------------------------------------------------------------------------


def triangles(n: int, seed: int) -> Case:
	"""A graph with a few high-degree vertices, and its triangles."""
	rng = random.Random(seed)
	pairs, ends = set(), [0, 1]
	for v in range(2, n):
		for u in {rng.choice(ends) for _ in range(3)}:
			pairs.add((u, v))
			ends += [u, v]
	data = Graph(n, [UndirectedEdge(p) for p in sorted(pairs)])
	triangle = Graph(3, [UndirectedEdge(p) for p in ((0, 1), (1, 2), (0, 2))])
	return data, triangle, find_instances(data, triangle)


def exact_steps(select: Callable[[int], object]) -> int:
	"""The least limit with which the exact search succeeds."""
	low, high = 0, 1
	while error_of(select, high) is not None:
		low, high = high, 2 * high
	while low < high:
		middle = (low + high) // 2
		if error_of(select, middle) is None:
			high = middle
		else:
			low = middle + 1
	return high


def selection_json(case: Case, theoretical: bool, modes: Sequence[Mode]) -> dict:
	data, pattern, candidates = case
	runs = []
	for mode in modes:
		for objective in Objective:

			def select(method, limit=None, mode=mode, objective=objective):
				return select_instances(
					data,
					pattern,
					candidates,
					mode,
					theoretical=theoretical,
					method=method,
					objective=objective,
					limit=limit,
				)

			run = {"mode": mode.value, "objective": objective.value}
			for method in (Method.GREEDY, Method.SWAPS, Method.EXACT):
				s = select(method)
				run[method.value] = {
					"instances": lines(s.instances),
					"length": real(s.length) if theoretical else s.length,
				}
			run["steps"] = steps = exact_steps(partial(select, Method.EXACT))
			run["error"] = error_of(select, Method.EXACT, steps - 1)
			runs.append(run)
	return {
		"data": text(data),
		"pattern": text(pattern),
		"candidates": lines(candidates),
		"theoretical": theoretical,
		"runs": runs,
	}


def selection() -> dict:
	rng = random.Random(9)
	cases = []
	while len(cases) < 36:
		data, pattern, planted = random_case(rng, extra=10)
		found = find_instances(data, pattern)
		if len(found) < 3:
			continue
		some = rng.sample(found, min(len(found), 6))
		case = data, pattern, [*some, planted[0]]
		cases.append(selection_json(case, len(cases) % 3 == 2, list(Mode)))
	additive = (Mode.LOSSLESS, Mode.NON_COLLAPSING)
	cases.append(selection_json(triangles(40, 1), False, additive))
	cases.append(selection_json(triangles(30, 2), True, additive))
	return {
		"description": "The disjoint instances that each method chooses among "
		"overlapping candidates, by mode and objective, and L(D|H) with them. steps is "
		"the least limit with which the exact search succeeds, and error what it says "
		"with one step less.",
		"cases": cases,
	}


# -- collections -----------------------------------------------------------------------


def parts(rng: random.Random, data: Graph, count: int) -> list[Graph]:
	"""A graph pulled apart into at most ``count`` graphs, along its connected parts."""
	home = list(range(data.num_vertices))

	def root(v: int) -> int:
		while home[v] != v:
			v = home[v]
		return v

	for e in data.edges:
		first, *rest = sorted(e.all_vertices())
		for v in rest:
			home[root(v)] = root(first)
	where = {r: rng.randrange(count) for r in sorted({root(v) for v in home})}
	graphs = []
	for i in sorted(set(where.values())):
		vertices = [v for v in range(data.num_vertices) if where[root(v)] == i]
		new = {v: r for r, v in enumerate(vertices)}
		edges = [
			UndirectedEdge({new[v] for v in e.vertices}, e.labels)
			if isinstance(e, UndirectedEdge)
			else DirectedEdge(
				{new[v] for v in e.tail}, {new[v] for v in e.head}, e.labels
			)
			for e in data.edges
			if min(e.all_vertices()) in new
		]
		labels = [data.vertex_labels[v] for v in vertices]
		graphs.append(Graph(len(vertices), edges, labels, data.alphabets))
	return graphs


def collection_json(
	data: list[Graph], pattern: Graph, t: GraphType, config: CodeConfig
) -> dict:
	found = find_in_collection(data, pattern)
	runs = []
	for mode in Mode:
		for objective in Objective:
			for theoretical in (False, True):
				s = select_in_collection(
					data,
					pattern,
					found,
					mode,
					t,
					config,
					theoretical,
					objective=objective,
				)
				chosen = (data, pattern, s.instances, s.compressed, mode, t, config)
				score = collection_score(*chosen, theoretical=theoretical)
				lengths = [score.pattern, score.data, score.uncompressed]
				run = {
					"mode": mode.value,
					"objective": objective.value,
					"theoretical": theoretical,
					"instances": [lines(x) for x in s.instances],
					"compressed": list(s.compressed),
					"length": real(s.length) if theoretical else s.length,
					"optimal": s.optimal,
					"score": [real(x) for x in lengths] if theoretical else lengths,
				}
				if not theoretical:
					run["bits"] = str(encode_collection(*chosen))
				runs.append(run)
	return {
		"data": format_dataset(Dataset(data)),
		"pattern": text(pattern),
		"graph_type": type_json(t),
		"config": config_name(config),
		"found": [lines(x) for x in found],
		"runs": runs,
	}


def collections() -> dict:
	rng = random.Random(10)
	cases = []
	while len(cases) < 40:
		data, pattern, _ = random_case(rng, copies=5, extra=3)
		graphs = parts(rng, data, 5)
		if len(graphs) < 2 and rng.random() < 0.9:
			continue
		t = Dataset(graphs).minimal_type()
		if len(cases) % 4 == 3:
			t = GraphType.general()
			graphs = [g.as_type(t) for g in graphs]
			alphabets = Alphabets(
				*(max(g.alphabets.size(p) for g in graphs) for p in Part)
			)
			graphs = [
				Graph(g.num_vertices, g.edges, g.vertex_labels, alphabets)
				for g in graphs
			]
			pattern = pattern.as_type(t)
		config = CodeConfig(
			rng.choice(COUNT_CODES), "refined", rng.choice(INTEGER_CODES)
		)
		cases.append(collection_json(graphs, pattern, t, config))
	return {
		"description": "Seeded random collections of graphs and every instance of a "
		"pattern in each. For every mode, objective and kind of length: the instances "
		"and graphs chosen, L(D|H), the scores as [L(H), L(D|H), L(D)], and the "
		"codeword. Every fourth has the general type.",
		"cases": cases,
	}

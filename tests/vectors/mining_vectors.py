"""The shared test vectors of mining (``mining/*.json``), for ``make_vectors``.

Graphs and instances are written as in ``compression_vectors``. Everything a search
finds is written down in order, so C++ must number the patterns, and lay them over the
data, as Python does.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from itgm import Alphabets, DirectedEdge, Graph, UndirectedEdge
from itgm.codes.canonical import relabel
from itgm.compression import Mode
from itgm.mining import MiningResult, mine
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS, canonical_generators
from itgm.mining.scoring import SELECTIONS
from tests.itgm.mining.helpers import bipartite, complete, cycle, star, undirected
from tests.vectors.compression_vectors import lines, text
from tests.vectors.forms import real

SEARCHES = 32
LEAST, MOST = 8, 60  # the patterns that each search finds


def random_data(rng: random.Random) -> Graph:
	"""A small random graph of any type, with labels from small alphabets."""
	n = rng.randint(3, 8)
	most = [rng.choice([0, 1, 1, 2]) for _ in range(3)]
	general = rng.random() < 0.4
	kinds = rng.choice(["u", "d", "ud"])

	def labels(part: int) -> list[int]:
		return rng.sample(range(2), rng.randint(1, most[part])) if most[part] else []

	def ends() -> list[int]:
		return [rng.randrange(n) for _ in range(rng.randint(1, 3))]

	edges, seen = [], set()
	for _ in range(rng.randint(3, 9)):
		if general:
			tail, head = ends(), ends()
		else:
			tail, head = ([v] for v in rng.sample(range(n), 2))
		if rng.choice(kinds) == "d":
			edge = DirectedEdge(tail, head, labels(2))
		else:
			edge = UndirectedEdge({*tail, *head}, labels(1))
		if general or edge.endpoint_key() not in seen:
			seen.add(edge.endpoint_key())
			edges.append(edge)
	alphabets = Alphabets(*(2 if x else 0 for x in most))
	return Graph(n, edges, [labels(0) for _ in range(n)], alphabets)


def importance(candidate) -> float:
	"""The function that some of the searches use; the C++ tests have the same one."""
	return candidate.num_instances - candidate.size / 4


def verdict(candidate) -> str:
	"""The filter that some of the searches use; the C++ tests have the same one."""
	return ("keep", "hide", "keep", "prune")[
		(candidate.num_instances + candidate.graph.num_vertices) % 4
	]


def found(result: MiningResult) -> dict:
	graph = result.extension_graph
	assert graph is not None
	return {
		"uncompressed": real(result.uncompressed),
		"complete": result.complete,
		"stopped": result.stopped,
		"sizes": [list(x) for x in result.sizes],
		"best": [p.id for p in result.patterns],
		"links": [f"{parent} {child}" for parent, child in graph.links],
		"patterns": [
			{
				"graph": text(p.graph),
				"size": p.size,
				"pattern_length": real(p.pattern_length),
				"data_length": real(p.data_length),
				"optimal": p.optimal,
				"importance": p.importance,
				"hidden": p.hidden,
				"chosen": lines(p.instances),
				"instances": lines(result.instances(p.id)),
			}
			for p in graph.patterns
		],
	}


def searches() -> dict:
	"""Searches of random graphs, with settings chosen at random."""
	rng = random.Random(16)
	cases = []
	while len(cases) < SEARCHES:
		data = random_data(rng)
		how = {
			"top_k": rng.choice([1, 3, 10]),
			"max_size": rng.choice([2, 3, 4, None]),
			"min_instances": rng.choice([1, 2, 2, 2, 3]),
			"duplicates": rng.choice(list(CHECKS)),
			"automorphisms": rng.choice(AUTOMORPHISMS),
			"selection": SELECTIONS[len(cases) % len(SELECTIONS)],
			"mode": rng.choice(list(Mode)).value,
			"theoretical": rng.random() < 0.2,
		}
		functions: dict[str, Callable] = {}
		if rng.random() < 0.3:
			functions["importance"] = importance
		if rng.random() < 0.3:
			functions["filter"] = verdict
		result = mine(
			data, save_instances="all", extension_graph=True, **how, **functions
		)
		if not LEAST <= len(result.extension_graph.patterns) <= MOST:
			continue
		cases.append(
			{"data": text(data), "settings": how}
			| {"functions": list(functions)}
			| found(result)
		)
	return {
		"description": "Searches of seeded random graphs: every pattern found, in "
		"order, with its scores, the instances chosen for it and all its instances, "
		"each as 'vertices : edges', and the 'parent child' steps between patterns. "
		"The functions, if any, are those of tests/vectors/mining_vectors.py.",
		"cases": cases,
	}


def symmetries() -> dict:
	"""Generators of automorphisms, in order."""
	rng = random.Random(5)
	graphs = [
		star(6),
		cycle(7),
		complete(5),
		bipartite(3, 3),
		undirected(7, [(0, 1), (2, 3), (4, 5)]),
		undirected(4, [(0, 1)] * 2 + [(1, 2)] * 3 + [(2, 3)] * 2),
		Graph(9, [DirectedEdge(range(4), range(3, 9))]),
		Graph(7, [UndirectedEdge({0, i, i + 1}) for i in (1, 3, 5)]),
		*(random_data(rng) for _ in range(12)),
	]
	cases = []
	for g in graphs:
		vertices = rng.sample(range(g.num_vertices), g.num_vertices)
		g = relabel(g, vertices, range(g.num_edges()))
		cases.append(
			{
				"graph": text(g),
				"generators": [" ".join(map(str, a)) for a in canonical_generators(g)],
			}
		)
	return {
		"description": "Graphs, and the generators of their automorphisms that the "
		"canonical-form search gives, each as the vertices that 0, 1, 2, ... go to.",
		"cases": cases,
	}

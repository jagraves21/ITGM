"""The shared test vectors of mining (``mining/*.json``), for ``make_vectors``.

Graphs and instances are written as in ``compression_vectors``. Everything a search
finds is written down in order, so C++ must number the patterns, and lay them over the
data, as Python does.
"""

from __future__ import annotations

import os
import random
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from itgm import Alphabets, Dataset, DirectedEdge, Graph, UndirectedEdge
from itgm.codes.canonical import relabel
from itgm.compression import Mode
from itgm.io.native import format_dataset
from itgm.mining import MiningResult, mine
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS, canonical_generators
from itgm.mining.scoring import SELECTIONS, TWO_STAGE
from tests.itgm.cli.run import DOC_EXAMPLES, run
from tests.itgm.mining.helpers import bipartite, complete, cycle, star, undirected
from tests.vectors.compression_vectors import lines, parts, text
from tests.vectors.forms import real

SEARCHES, BEAMS, ORDERED, RANDOM, INITIAL = 32, 12, 12, 12, 16
COLLECTIONS = 40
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


def spread(candidate) -> float:
	"""The importance function that some of the searches of collections use."""
	return candidate.num_graphs + candidate.size / 4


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
	return {
		"description": "Searches of seeded random graphs: every pattern found, in "
		"order, with its scores, the instances chosen for it and all its instances, "
		"each as 'vertices : edges', and the 'parent child' steps between patterns. "
		"The functions, if any, are those of tests/vectors/mining_vectors.py. A "
		"beam_width stands for a beam search, and a search with initial patterns "
		"starts from those.",
		"cases": [
			*random_searches(16, SEARCHES),
			*random_searches(17, BEAMS, beam),
			*random_searches(18, ORDERED, one_at_a_time),
			*random_searches(19, RANDOM, random_walks),
			*random_searches(20, INITIAL, any_search, initial=True),
		],
	}


def collections() -> dict:
	"""Searches of collections, with settings chosen at random."""
	rng = random.Random(21)
	cases: list[dict] = []
	while len(cases) < COLLECTIONS:
		graphs = parts(rng, random_data(rng), 4)
		graphs += rng.choices(graphs, k=rng.randint(2 - min(len(graphs), 2), 3))
		how = {
			"top_k": rng.choice([1, 3, 10]),
			"max_size": rng.choice([2, 3, 4, None]),
			"min_instances": rng.choice([1, 2, 2, 3]),
			"min_graphs": rng.choice([1, 1, 2]),
			"duplicates": rng.choice(list(CHECKS)),
			"automorphisms": rng.choice(AUTOMORPHISMS),
			"selection": SELECTIONS[len(cases) % len(SELECTIONS)],
			"mode": rng.choice(list(Mode)).value,
			"theoretical": rng.random() < 0.2,
		} | any_search(rng)
		functions: dict[str, Callable] = {}
		if rng.random() < 0.3:
			functions["importance"] = spread
		if rng.random() < 0.3:
			functions["filter"] = verdict
		result = mine(
			Dataset(graphs),
			save_instances="all",
			extension_graph=True,
			**how,
			**functions,
		)
		if not LEAST <= len(result.extension_graph.patterns) <= MOST:
			continue
		names = ["spread" if x == "importance" else x for x in functions]
		case = {"data": format_dataset(Dataset(graphs)), "settings": how}
		case |= {"functions": names} | found(result)
		for x, p in zip(case["patterns"], result.extension_graph.patterns, strict=True):
			x["num_graphs"] = p.num_graphs
			x["by_graph"] = [lines(some) for some in p.instances_by_graph]
		cases.append(case)
	return {
		"description": "Searches of seeded random collections of graphs, as in "
		"searches.json. The instances have the numbers of all graphs in one "
		"sequence, except that by_graph has those chosen in each graph, with that "
		"graph's own numbers. num_graphs says how many graphs have the pattern.",
		"cases": cases,
	}


def beam(rng: random.Random) -> dict:
	return {"search": "beam", "beam_width": rng.choice([1, 2, 4])}


def one_at_a_time(rng: random.Random) -> dict:
	return {
		"search": rng.choice(["depth-first", "best-first"]),
		"max_patterns": rng.choice([None, 20, 50]),
	}


def random_walks(rng: random.Random) -> dict:
	return {
		"search": "random",
		"max_patterns": rng.choice([None, 20, 50]),
		"draws": rng.choice([1, 2, 8]),
		"seed": rng.choice([0, rng.getrandbits(64)]),
	}


def any_search(rng: random.Random) -> dict:
	return rng.choice([lambda _: {}, beam, one_at_a_time, random_walks])(rng)


def some_patterns(rng: random.Random, data: Graph, most: int | None) -> list[Graph]:
	"""Up to three patterns of the data, numbered in another way."""
	size = min(3, most or 3)
	result = mine(data, min_instances=1, max_size=size, extension_graph=True)
	out = []
	for p in rng.choices(result.extension_graph.patterns, k=rng.randint(1, 3)):
		n, m = p.graph.num_vertices, p.graph.num_edges()
		out.append(relabel(p.graph, rng.sample(range(n), n), rng.sample(range(m), m)))
	return out


def random_searches(
	seed: int,
	count: int,
	search: Callable[[random.Random], dict] | None = None,
	initial: bool = False,
) -> list[dict]:
	"""``count`` searches, breadth-first or as the settings that ``search`` gives
	say, with ``initial`` patterns or without."""
	rng = random.Random(seed)
	cases: list[dict] = []
	while len(cases) < count:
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
		if how["selection"] == TWO_STAGE and len(cases) % 3:
			how["rescore"] = len(cases) % 3
		functions: dict[str, Callable] = {}
		if rng.random() < 0.3:
			functions["importance"] = importance
		if rng.random() < 0.3:
			functions["filter"] = verdict
		if search is not None:
			how |= search(rng)
		given = some_patterns(rng, data, how["max_size"]) if initial else None
		result = mine(
			data,
			save_instances="all",
			extension_graph=True,
			initial_patterns=given,
			**how,
			**functions,
		)
		if not LEAST <= len(result.extension_graph.patterns) <= MOST:
			continue
		if search is beam and result.complete and result.exhaustive:
			continue
		cases.append(
			{"data": text(data), "settings": how}
			| ({"initial": [text(g) for g in given]} if given else {})
			| {"functions": list(functions)}
			| found(result)
		)
	return cases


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


def folder_steps() -> list[tuple[dict[str, str], list[str]]]:
	"""Data files, and the command lines to run one after another in their folder."""
	example = DOC_EXAMPLES / "compression-data" / "compression-data"
	named = {
		"data.itgm": example.with_suffix(".itgm").read_text(encoding="utf-8"),
		"data.labels": example.with_suffix(".labels").read_text(encoding="utf-8"),
	}
	initial = {
		"two.itgm": "itgm dataset 1\nalphabets 3 1 3\n"
		"graph 3\nv 0 0\nv 1 1\nv 2 0\nd 0 -> 1 : 0\nd 1 -> 2 : 1\n"
		"graph 1\nv 0 2\n",
		"apart.itgm": "itgm graph 1\ngraph 2\nv 0 0\nv 1 1\n",
		"none.itgm": "itgm graph 1\ngraph 2\nv 0 0\nv 1 1\nu 0 1 : 0\n",
	}
	rng = random.Random(3)
	graphs = [{"data.itgm": text(random_data(rng))} for _ in range(4)]
	collection = {
		"data.itgm": "itgm dataset 1\nalphabets 2 0 2\n"
		"graph 4\nv 0 0\nv 1 1\nv 2 0\nv 3 1\nd 0 -> 1 : 1\nd 1 -> 2 : 0\n"
		"d 2 -> 3 : 1\n"
		"graph 1\nv 0 1\n"
		"graph 5\nv 0 1\nv 1 0\nv 2 1\nv 3 0\nv 4 0\nd 1 -> 0 : 1\nd 0 -> 3 : 0\n"
		"d 3 -> 2 : 1\nd 2 -> 4 : 0\n",
		"data.labels": "itgm labels 1\n[vertex]\n0 A\n1 B\n",
	}
	mine_all = "mine data.itgm -o run --max-disk 20MB --save-instances all"
	small = "mine data.itgm -o run --max-disk 2500 --min-instances 1"
	go_on = "mine --resume run --max-disk 20MB"
	return [
		(
			named,
			[
				f"{mine_all} --extension-graph --max-size 3",
				"results info run",
				"results list run --sort size",
				"results show run 11",
				"results show run 99",
				"results check run",
				"results combine run",
				"results combine run",
				f"{mine_all} --max-size 3",
				go_on,
			],
		),
		(
			named,
			[
				"mine data.itgm -o run --max-disk 3500 --save-instances all",
				"results info run",
				"results list run --limit 5",
				"results show run 5 --limit 1",
				"results check run",
				"results combine run",
				"mine --resume run --max-disk 3600 --max-size 5",
				"mine --resume run --max-disk 20MB --max-size 1",
				go_on,
				"results list run",
			],
		),
		(graphs[0], [f"{mine_all} --combine --max-size 3", "results check run"]),
		(graphs[1], [small, "results list run", go_on, "results info run"]),
		(graphs[2], [f"{small} --automorphisms lookup --extension-graph", go_on]),
		(
			named,
			[
				f"{small} --search beam --beam-width 2",
				"results info run",
				go_on,
				"results info run",
			],
		),
		(graphs[3], [f"{small} --save-instances none --max-size 4", f"{go_on}"]),
		(
			named,
			[
				f"{mine_all} --search best-first --extension-graph --max-patterns 9",
				"results info run",
				"results show run 5 --limit 1",
				"results check run",
				"results combine run",
				f"{go_on} --max-size 3",
				f"{go_on} --max-patterns 14",
				f"{go_on} --max-patterns 1000",
				"results info run",
			],
		),
		(
			graphs[1],
			[
				"mine data.itgm -o run --max-disk 7KB --min-instances 1 "
				"--search random --seed 3 --automorphisms lookup",
				"results info run",
				f"{go_on} --max-patterns 30",
			],
		),
		(
			graphs[2],
			[
				"mine data.itgm -o run --max-disk 20MB --min-instances 1 "
				"--search depth-first --max-patterns 12",
				f"{go_on} --max-patterns 60",
			],
		),
		(
			named | initial,
			[
				f"{small} --initial-patterns two.itgm --extension-graph",
				"results info run",
				"results check run",
				f"{go_on} --max-size 1",
				go_on,
				"results info run",
				"results check run",
			],
		),
		(
			named | initial,
			[
				f"{mine_all} --initial-patterns two.itgm --pattern-graph 1 "
				"--search best-first --max-patterns 4",
				"results info run",
				go_on + " --max-patterns 1000",
				"mine data.itgm --initial-patterns two.itgm --max-size 1",
				"mine data.itgm --pattern-graph 1",
				"mine --resume run --initial-patterns two.itgm",
				"mine data.itgm --initial-patterns apart.itgm",
				"mine data.itgm --initial-patterns none.itgm",
			],
		),
		(
			collection,
			[
				f"{mine_all} --extension-graph --max-size 4 --min-instances 1",
				"results info run",
				"results list run --sort id",
				"results show run 4",
				"results show run 5 --limit 1",
				"results check run",
				"results combine run",
			],
		),
		(
			collection,
			[
				f"{small} --min-graphs 2",
				"results info run",
				"results list run",
				go_on,
				"results info run",
				"results check run",
			],
		),
		(
			collection,
			[
				f"{mine_all} --search best-first --extension-graph --max-patterns 7 "
				"--min-instances 1",
				"results info run",
				"results show run 4",
				f"{go_on} --max-patterns 1000",
				"results info run",
				"results check run",
			],
		),
		(
			collection,
			[
				"mine data.itgm -o run --max-disk 20MB --min-instances 1 "
				"--search depth-first --max-patterns 9 --save-instances none",
				f"{go_on} --max-patterns 60",
				"results show run 4",
			],
		),
	]


def contents(folder: Path) -> dict[str, list[str]]:
	"""The lines of each text file in a folder, and the others in hexadecimal digits."""
	out = {}
	for path in sorted(folder.iterdir()):
		data = path.read_bytes()
		if path.suffix == ".bin":
			digits = data.hex()
			out[path.name] = [digits[i : i + 80] for i in range(0, len(digits), 80)]
		else:
			out[path.name] = data.decode().split("\n")
	return out


def folders() -> dict:
	"""Results folders that the command-line tools write and read."""
	cases = []
	old = Path.cwd()
	for files, commands in folder_steps():
		with TemporaryDirectory() as folder:
			os.chdir(folder)
			try:
				for name, content in files.items():
					Path(name).write_text(content, encoding="utf-8", newline="\n")
				steps, before = [], None
				for command in commands:
					r = run(command.split())
					step = {
						"args": command.split(),
						"status": r.status,
						"stdout": r.out,
						"stderr": r.err,
					}
					after = contents(Path("run"))
					if after != before:
						step["files"] = before = after
					steps.append(step)
			finally:
				os.chdir(old)
		cases.append({"data": files, "steps": steps})
	return {
		"description": "Command lines of itgm mine and itgm results, run one after "
		"another in a folder with the data files, with their exit status and output. "
		"After each one that changes the results folder, called run, follow its "
		"files: text files as lines, and .bin files as hexadecimal digits, written "
		"on a little-endian machine.",
		"cases": cases,
	}

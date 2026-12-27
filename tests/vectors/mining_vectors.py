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

from itgm import Alphabets, DirectedEdge, Graph, UndirectedEdge
from itgm.codes.canonical import relabel
from itgm.compression import Mode
from itgm.mining import MiningResult, mine
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS, canonical_generators
from itgm.mining.scoring import SELECTIONS
from tests.itgm.cli.run import DOC_EXAMPLES, run
from tests.itgm.mining.helpers import bipartite, complete, cycle, star, undirected
from tests.vectors.compression_vectors import lines, text
from tests.vectors.forms import real

SEARCHES, BEAMS, ORDERED, RANDOM = 32, 12, 12, 12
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
	return {
		"description": "Searches of seeded random graphs: every pattern found, in "
		"order, with its scores, the instances chosen for it and all its instances, "
		"each as 'vertices : edges', and the 'parent child' steps between patterns. "
		"The functions, if any, are those of tests/vectors/mining_vectors.py. A "
		"beam_width stands for a beam search.",
		"cases": [
			*random_searches(16, SEARCHES),
			*random_searches(17, BEAMS, beam),
			*random_searches(18, ORDERED, one_at_a_time),
			*random_searches(19, RANDOM, random_walks),
		],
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


def random_searches(
	seed: int, count: int, search: Callable[[random.Random], dict] | None = None
) -> list[dict]:
	"""``count`` searches, breadth-first or as the settings that ``search`` gives
	say."""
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
		functions: dict[str, Callable] = {}
		if rng.random() < 0.3:
			functions["importance"] = importance
		if rng.random() < 0.3:
			functions["filter"] = verdict
		if search is not None:
			how |= search(rng)
		result = mine(
			data, save_instances="all", extension_graph=True, **how, **functions
		)
		if not LEAST <= len(result.extension_graph.patterns) <= MOST:
			continue
		if search is beam and result.complete and result.exhaustive:
			continue
		cases.append(
			{"data": text(data), "settings": how}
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
	rng = random.Random(3)
	graphs = [{"data.itgm": text(random_data(rng))} for _ in range(4)]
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

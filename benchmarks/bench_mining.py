"""Compare the duplicate checks of the miner, its backends, and its ways to search,
and time it on collections of graphs.

Usage::

    python benchmarks/bench_mining.py --out mining.csv
    python benchmarks/bench_mining.py --summary mining.csv
    python benchmarks/bench_mining.py --backends
    python benchmarks/bench_mining.py --beams
    python benchmarks/bench_mining.py --searches
    python benchmarks/bench_mining.py --collections

``--backends`` runs :func:`~itgm.mining.miner.mine` with its default settings on the C++
and the pure-Python backend, checks that the results are equal, and prints a Markdown
table of the times.

``--beams`` compares beam searches with the full one, all with the default settings: a
Markdown table of the time, how many patterns were scored, the bits that the best
pattern saves, and how many of the full search's best 10 patterns were found.

``--searches`` compares all ways to search without a largest size: a Markdown table of
the bits that the best pattern found within 1, 3 and 10 seconds saves, by its first
score, with how many patterns were found by then and the size of the largest. A
breadth-first or beam search ends earlier when the next size may not fit in memory.

``--collections`` mines collections of small labeled graphs, which look like molecules,
with the default settings: a Markdown table of the time on each backend for every number
of graphs given. Pure Python only gets those with at most ``PURE_MOST`` graphs.

Otherwise, every search runs in a process of its own, with one of the ``duplicates``
checks, in memory or with a results folder. It finds the same patterns whichever check
it uses, which is verified, and scores them with ``greedy``. To measure its parts, the
search is always the one in Python; with the C++ backend, the canonical forms and the
scoring are in C++. The CSV columns, one row per search, are:

``graph``, ``size``
    The data graph, by its name in ``GRAPHS``, and the largest pattern size searched.
``check``, ``automorphisms``, ``store``
    What is compared. ``store`` is ``memory`` or ``disk``.
``seconds``
    The whole search.
``check_seconds``
    Recognizing duplicates: the work of the check itself, building the graph and
    collecting the instances of patterns that turn out to be known, and for
    ``backward``, making the table of the instances of each pattern being extended.
``automorphism_seconds``, ``scoring_seconds``
    Finding automorphisms, and choosing instances and measuring lengths.
``peak_mb``
    The most memory the process used, less what it used before the search. Empty on
    Windows.
``read_mb``, ``written_mb``
    What the search read from files and wrote to them. Empty except on Linux.
``patterns``, ``instances``
    What the search found, over all sizes.
``built``
    How many extensions were new patterns. Those without two disjoint instances are
    then dropped.
``duplicates``, ``caught_early``
    How many extensions were known patterns, and how many of them were recognized
    before their instances were collected.
``answer``
    A checksum of the patterns, the instances chosen for each, and the scores.

``--summary`` prints Markdown tables of the medians over ``--repeat`` runs.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import subprocess
import sys
import tempfile
import time
import zlib
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path

from itgm import Alphabets, Dataset, Graph, UndirectedEdge, _backend, _pure
from itgm.codes import canonical_graph
from itgm.io import read_graph
from itgm.mining import Miner, duplicates, mine
from itgm.mining import search as python_search
from itgm.mining.duplicates import CHECKS, GraphCheck, LookupCheck
from itgm.mining.extend import Extension
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.scoring import Scorer
from itgm.mining.settings import ONE_AT_A_TIME, SEARCHES

try:
	import resource
except ImportError:  # Windows
	resource = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_graphs import make, simple  # noqa: E402
from timing import median  # noqa: E402

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "docs" / "examples"
STORES = ("memory", "disk")
WIDTHS = (1, 4, 10, 50, 200)
SECONDS = (1, 3, 10)
COLLECTIONS, COLLECTION_SIZE, PURE_MOST = (10, 100, 1_000, 10_000), 3, 1_000
RESULTS = (
	"seconds",
	"check_seconds",
	"automorphism_seconds",
	"scoring_seconds",
	"peak_mb",
	"read_mb",
	"written_mb",
	"patterns",
	"instances",
	"built",
	"duplicates",
	"caught_early",
	"answer",
)
COLUMNS = ("graph", "size", "check", "automorphisms", "store", *RESULTS)
MB = 10**6


def karate() -> Graph:
	"""Zachary's karate club: a small real graph with a few vertices of high degree."""
	import networkx as nx

	from itgm.io import from_networkx

	edges = nx.Graph(nx.karate_club_graph().edges())
	return from_networkx(edges)[0]


def random_graph(n: int, m: int, labels: int = 0, most: int = 1) -> Graph:
	"""A random simple graph, with 1 to ``most`` of ``labels`` labels on each vertex."""
	rng = random.Random(f"mining-{n}-{m}-{labels}-{most}")
	g = simple(rng, n, m)
	if not labels:
		return g
	sets = [rng.sample(range(labels), rng.randint(1, most)) for _ in range(n)]
	return Graph(n, g.edges, sets, Alphabets(labels, 0, 0))


def molecule(rng: random.Random) -> Graph:
	"""A random connected graph that looks like a molecule: 10 to 30 vertices with 4
	labels, some far more common than others, of degree at most 4, and few cycles."""
	n = rng.randint(10, 30)
	degree, edges = [0] * n, set()

	def join(u: int, v: int) -> None:
		if max(degree[u], degree[v]) < 4 and (u, v) not in edges:
			edges.add((u, v))
			degree[u] += 1
			degree[v] += 1

	for v in range(1, n):
		join(rng.choice([u for u in range(v) if degree[u] < 4][-6:]), v)
	for _ in range(3):
		join(*sorted(rng.sample(range(n), 2)))
	labels = rng.choices(range(4), (12, 4, 3, 1), k=n)
	return Graph(
		n,
		[UndirectedEdge(e) for e in sorted(edges)],
		[[x] for x in labels],
		Alphabets(4, 0, 0),
	)


def molecules(count: int) -> Dataset:
	rng = random.Random("molecules")
	return Dataset([molecule(rng) for _ in range(count)])


def example(name: str) -> Graph:
	return read_graph(EXAMPLES / name / f"{name}.itgm")


GRAPHS: dict[str, tuple[Callable[[], Graph], int]] = {
	"tiny": (lambda: random_graph(12, 16, 2), 3),
	"karate": (karate, 5),
	"small-labeled": (lambda: random_graph(100, 200, 4), 5),
	"toy-labeled": (lambda: example("toy-labeled-graph"), 13),
	"toy-multi-labeled": (lambda: example("toy-multi-labeled-graph-pattern"), 9),
	"large": (lambda: random_graph(3_000, 4_000), 4),
	"large-labeled": (lambda: random_graph(5_000, 10_000, 4), 3),
	"large-multi-labeled": (lambda: random_graph(1_000, 1_500, 6, 3), 3),
	"general": (lambda: make("general", 100, 2), 2),
}
"""The data graphs, and how large the patterns get."""


class Clock:
	"""Adds up the time spent in some functions."""

	def __init__(self) -> None:
		self.total = 0.0

	def wrap(self, function: Callable) -> Callable:
		def timed(*args):
			start = time.perf_counter()
			try:
				return function(*args)
			finally:
				self.total += time.perf_counter() - start

		return timed


class Watch:
	"""A duplicate check that measures another one."""

	seconds = 0.0
	new = 0
	known = 0
	early = 0

	def __init__(self, check: duplicates.DuplicateCheck) -> None:
		self._check = check
		self._collected = 0.0

	def start(self, parent) -> None:
		start = time.perf_counter()
		self._check.start(parent)
		Watch.seconds += time.perf_counter() - start

	def find(self, extension) -> int | None:
		start = time.perf_counter()
		if isinstance(self._check, (GraphCheck, LookupCheck)):
			extension.graph  # noqa: B018
		built = time.perf_counter()
		number = self._check.find(extension)
		end = time.perf_counter()
		# A new pattern needs its graph whatever the check is.
		Watch.seconds += end - (built if number is None else start)
		Watch.known += number is not None
		Watch.early += number is not None
		self._collecting = end
		return number

	def add(self, extension, instances) -> int:
		start, count = time.perf_counter(), self._check.count
		number = self._check.add(extension, instances)
		Watch.seconds += time.perf_counter() - start
		if number < count:
			Watch.seconds += start - self._collecting
			Watch.known += 1
		else:
			Watch.new += 1
		return number


class Answer:
	"""A checksum of everything that a search finds, taken as it finishes each size."""

	def __init__(self, store) -> None:
		self.value, self.seconds = 0, 0.0
		self._commit = store.commit
		store.commit = self._add

	def _add(self, level) -> None:
		start = time.perf_counter()
		for p in level.patterns:
			text = f"{p.id} {p.graph} {p.num_instances} {p.mdl} {self._chosen(p)}"
			self.value = zlib.crc32(text.encode(), self.value)
		self.seconds += time.perf_counter() - start
		self._commit(level)

	@staticmethod
	def _chosen(p) -> list:
		"""The chosen instances, whichever way a symmetric pattern lies on them."""
		labels = [sorted(x) for x in p.graph.vertex_labels]
		return sorted(
			(sorted(x.edges), sorted(zip(x.vertices, labels, strict=True)))
			for x in p.instances
		)


def _file_bytes() -> tuple[int, int] | None:
	try:
		text = Path("/proc/self/io").read_text()
	except OSError:
		return None
	values = dict(line.split(": ") for line in text.splitlines())
	return int(values["rchar"]), int(values["wchar"])


def _peak() -> float | None:
	if resource is None:
		return None
	peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
	return peak / MB if sys.platform == "darwin" else peak * 1024 / MB


def search(graph: str, size: int, check: str, automorphisms: str, store: str) -> dict:
	"""Run one search in this process and measure it."""
	data = GRAPHS[graph][0]()
	symmetry, scoring = Clock(), Clock()
	backend = _backend.active()
	backend.search, backend.memory_store = _pure.search, _pure.memory_store
	python_search.CHECKS = {check: lambda: Watch(CHECKS[check]())}
	python_search.canonical_generators = symmetry.wrap(
		python_search.canonical_generators
	)
	Extension.lookup_generators = symmetry.wrap(Extension.lookup_generators)
	for name in ("select", "has_disjoint", "pattern_length"):
		setattr(Scorer, name, scoring.wrap(getattr(Scorer, name)))
	with tempfile.TemporaryDirectory() as folder:
		m = Miner(
			data,
			duplicates=check,
			automorphisms=automorphisms,
			selection="greedy",
			output=Path(folder) / "run" if store == "disk" else None,
		)
		answer = Answer(m._store)
		scoring.total = 0.0
		before, files = _peak(), _file_bytes()
		start = time.perf_counter()
		while m.size < size and not m.finished:
			m.step()
		seconds = time.perf_counter() - start - answer.seconds
		peak, after = _peak(), _file_bytes()
		result = m.result()
		m._store.close()
	return {
		"seconds": seconds,
		"check_seconds": Watch.seconds,
		"automorphism_seconds": symmetry.total,
		"scoring_seconds": scoring.total,
		"peak_mb": None if peak is None else peak - before,
		"read_mb": files and (after[0] - files[0]) / MB,
		"written_mb": files and (after[1] - files[1]) / MB,
		"patterns": sum(x.patterns for x in result.sizes),
		"instances": sum(x.instances for x in result.sizes),
		"built": Watch.new,
		"duplicates": Watch.known,
		"caught_early": Watch.early,
		"answer": f"{answer.value:08x}",
	}


def in_new_process(how: tuple[str, int, str, str, str]) -> dict:
	command = [sys.executable, __file__, "--one", *map(str, how)]
	out = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True).stdout
	return dict(zip(COLUMNS, how, strict=False)) | json.loads(out)


def compare(
	graphs: list[str], sources: list[str], stores: list[str], repeat: int, jobs: int
) -> list[dict]:
	"""Run every search ``repeat`` times, ``jobs`` at a time."""
	searches = [
		(graph, GRAPHS[graph][1], check, source, store)
		for _ in range(repeat)
		for graph in graphs
		for store in stores
		for source in sources
		for check in CHECKS
	]
	with ThreadPoolExecutor(jobs) as pool:
		rows = list(pool.map(in_new_process, searches))
	for graph in graphs:
		same = ("patterns", "instances", "built", "duplicates", "answer")
		found = {tuple(r[x] for x in same) for r in rows if r["graph"] == graph}
		if len(found) != 1:
			raise SystemExit(f"the searches of {graph} do not agree: {found}")
	return rows


def compare_backends(graphs: list[str], repeat: int) -> str:
	"""A Markdown table of the median time that each backend takes."""
	names = _backend.available()
	lines = [
		"| Graph | Largest size | " + " | ".join(f"{x} (s)" for x in names) + " |",
		"|" + " --- |" * (len(names) + 2),
	]
	for graph in graphs:
		make_graph, size = GRAPHS[graph]
		data, results, cells = make_graph(), [], []
		for name in names:
			_backend.activate(_backend.load(name))
			times = []
			for _ in range(repeat):
				start = time.perf_counter()
				results.append(mine(data, max_size=size))
				times.append(time.perf_counter() - start)
			cells.append(f"{median(times):.2f}")
		if any(result != results[0] for result in results):
			raise SystemExit(f"the backends do not agree about {graph}")
		lines.append(f"| `{graph}` | {size} | " + " | ".join(cells) + " |")
	return "\n".join(lines)


def compare_beams(graphs: list[str], repeat: int) -> str:
	"""A Markdown table of beam searches of each width, next to the full search."""
	lines = [
		"| Graph | Largest size | Beam width | Time (s) | Patterns scored | Most bits "
		"saved | Of the best 10 |",
		"|" + " --- |" * 7,
	]
	for graph in graphs:
		make_graph, size = GRAPHS[graph]
		data, full = make_graph(), set()
		for width in (None, *WIDTHS):
			how = {} if width is None else {"search": "beam", "beam_width": width}
			times = []
			for _ in range(repeat):
				start = time.perf_counter()
				result = mine(data, max_size=size, **how)
				times.append(time.perf_counter() - start)
			best = {canonical_graph(p.graph) for p in result.patterns}
			full = full if width else best
			cells = (
				f"`{graph}`",
				str(size),
				str(width or "all"),
				f"{median(times):.2f}",
				f"{sum(x.patterns for x in result.sizes):,}",
				f"{max((p.bits_saved for p in result.patterns), default=0):,}",
				f"{len(best & full)} of {len(full)}",
			)
			lines.append("| " + " | ".join(cells) + " |")
	return "\n".join(lines)


def compare_collections(counts: list[int], repeat: int) -> str:
	"""A Markdown table of the time to mine collections of ``counts`` graphs."""
	names = _backend.available()
	lines = [
		"| Graphs | Vertices | Edges | Patterns | Instances | Bits saved | Graphs with "
		"the best | " + " | ".join(f"{x} (s)" for x in names) + " |",
		"|" + " --- |" * (len(names) + 7),
	]
	for count in counts:
		data, results, cells = molecules(count), [], []
		for name in names:
			if name == "python" and count > PURE_MOST:
				cells.append("")
				continue
			_backend.activate(_backend.load(name))
			times = []
			for _ in range(repeat):
				start = time.perf_counter()
				results.append(mine(data, max_size=COLLECTION_SIZE))
				times.append(time.perf_counter() - start)
			cells.append(f"{median(times):.2f}")
		if not results:
			continue
		if any(result != results[0] for result in results):
			raise SystemExit(f"the backends do not agree about {count} graphs")
		best, sizes = results[0].patterns[0], results[0].sizes
		numbers = (
			count,
			sum(g.num_vertices for g in data),
			sum(g.num_edges() for g in data),
			sum(x.patterns for x in sizes),
			sum(x.instances for x in sizes),
			best.bits_saved,
			best.num_graphs,
		)
		lines.append("| " + " | ".join([*(f"{x:,}" for x in numbers), *cells]) + " |")
	return "\n".join(lines)


def compare_searches(graphs: list[str]) -> str:
	"""A Markdown table of what each way to search finds in the same time."""
	titles = " | ".join(f"{n} s" for n in SECONDS)
	lines = [
		f"| Graph | Search | {titles} | Patterns | Largest size | Ended after (s) |",
		"|" + " --- |" * (len(SECONDS) + 5),
	]
	for graph in graphs:
		data = GRAPHS[graph][0]()
		for search in SEARCHES:
			lines.append(
				f"| `{graph}` | {search} | {' | '.join(follow(data, search))} |"
			)
	return "\n".join(lines)


def follow(data: Graph, search: str) -> list[str]:
	"""The cells of :func:`compare_searches` for one search."""
	saved: list[str] = []
	count, best, size = 0, 0, 0

	def watch(status):
		nonlocal count, best, size
		while len(saved) < len(SECONDS) and status.seconds >= SECONDS[len(saved)]:
			saved.append(f"{best:,}")
		if len(saved) == len(SECONDS):
			status.stop()
		elif status.pattern is not None:
			count += 1
			best = max(best, status.pattern.bits_saved)
			size = max(size, status.size)

	limit = {"max_patterns": 10**9} if search in ONE_AT_A_TIME else {}
	start = time.perf_counter()
	mine(data, search=search, watch=watch, **limit)
	seconds = f"{time.perf_counter() - start:.1f}" if len(saved) < len(SECONDS) else ""
	# A search that ended early has nothing better later on.
	saved += [f"{best:,}"] * (len(SECONDS) - len(saved))
	return [*saved, f"{count:,}", str(size), seconds]


def summary(rows: list[dict]) -> str:
	"""A Markdown table for each graph, store and source of automorphisms."""
	groups: dict[tuple, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
	for r in rows:
		key = (r["graph"], r["size"], r["store"], r["automorphisms"])
		groups[key][r["check"]].append(r)
	titles = ("total (s)", "check (s)", "automorphisms (s)", "scoring (s)")
	head = ["check", *titles, "peak (MB)", "read (MB)", "written (MB)", "caught early"]
	lines = []
	for (graph, size, store, source), checks in groups.items():
		one = next(iter(checks.values()))[0]
		lines += [
			f"### {graph}, up to size {size}, {store}, automorphisms from {source}",
			"",
			f"{int(one['patterns']):,} patterns, {int(one['instances']):,} instances, "
			f"{int(one['built']):,} extensions built, {int(one['duplicates']):,} "
			"duplicates",
			"",
			"| " + " | ".join(head) + " |",
			"|" + " --- |" * len(head),
		]
		for check, runs in checks.items():
			cells = [check]
			for name, digits in zip(RESULTS[:7], (2, 2, 2, 2, 0, 1, 1), strict=True):
				values = [float(r[name]) for r in runs if r[name] not in (None, "")]
				cells.append(f"{median(values):.{digits}f}" if values else "")
			cells.append(f"{int(runs[0]['caught_early']):,}")
			lines.append("| " + " | ".join(cells) + " |")
		lines.append("")
	return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
	parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	parser.add_argument(
		"--graphs", nargs="+", choices=list(GRAPHS), default=list(GRAPHS)[1:]
	)
	parser.add_argument(
		"--automorphisms", nargs="+", choices=AUTOMORPHISMS, default=["canonical"]
	)
	parser.add_argument("--stores", nargs="+", choices=STORES, default=list(STORES))
	parser.add_argument("--repeat", type=int, default=3)
	parser.add_argument(
		"--jobs", type=int, default=1, help="how many searches to run at a time"
	)
	parser.add_argument("--out", type=Path, help="write the CSV here, not to stdout")
	parser.add_argument("--summary", type=Path, nargs="+", metavar="CSV")
	parser.add_argument(
		"--backends", action="store_true", help="compare the backends instead"
	)
	parser.add_argument(
		"--beams", action="store_true", help="compare beam widths instead"
	)
	parser.add_argument(
		"--searches", action="store_true", help="compare the ways to search instead"
	)
	parser.add_argument(
		"--collections",
		type=int,
		nargs="*",
		metavar="N",
		help="mine collections of N graphs instead (default: "
		f"{' '.join(map(str, COLLECTIONS))})",
	)
	parser.add_argument("--one", nargs=5, help=argparse.SUPPRESS)
	args = parser.parse_args(argv)
	if args.one:
		graph, size, *how = args.one
		print(json.dumps(search(graph, int(size), *how)))
		return
	if args.summary:
		rows = []
		for path in args.summary:
			with path.open(newline="") as f:
				rows += list(csv.DictReader(f))
		print(summary(rows))
		return
	if args.backends:
		print(compare_backends(args.graphs, args.repeat))
		return
	if args.beams:
		print(compare_beams(args.graphs, args.repeat))
		return
	if args.collections is not None:
		print(compare_collections(args.collections or COLLECTIONS, args.repeat))
		return
	if args.searches:
		print(compare_searches(args.graphs))
		return
	rows = compare(args.graphs, args.automorphisms, args.stores, args.repeat, args.jobs)
	with open(args.out, "w", newline="") if args.out else nullcontext(sys.stdout) as f:
		writer = csv.DictWriter(f, COLUMNS)
		writer.writeheader()
		writer.writerows(rows)


if __name__ == "__main__":
	main()

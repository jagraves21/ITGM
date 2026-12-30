"""Time the search for anomalies, next to the mining that comes before it.

Usage::

    python benchmarks/bench_anomalies.py
    python benchmarks/bench_anomalies.py --sizes 100 1000 --graphs orders

Each data graph is mined first, on the active backend, and its best pattern is the norm.
The Markdown table has a row for each graph, with the times in seconds:

``mine``
    Mining the data, up to the size in ``GRAPHS``. This is the first of the two steps.
``instances``
    Finding every instance of the norm. This is the only work that mining did before.
``1 change``, ``2 changes``
    Finding and scoring the changed and missing parts, instances included.
``extra``
    The same for the extra parts.

The graphs ``orders`` and ``network`` are made for each number of ``--sizes``:

``orders``
    That many small separate parts, like ``docs/examples/orders``, most of them alike.
``network``
    A random graph with that many vertices, twice as many edges, and 4 vertex labels.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from collections.abc import Callable
from pathlib import Path

from itgad import _backend as searches
from itgad import find_anomalies
from itgm import Alphabets, Graph, UndirectedEdge, _backend
from itgm.mining import mine

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_graphs import simple  # noqa: E402
from timing import median  # noqa: E402

LIMIT = 10_000_000


def orders(n: int) -> Graph:
	"""``n`` orders with a customer, an item and a payment. A few have another label
	for the payment or none, and one in six has an extra part."""
	rng = random.Random(f"orders-{n}")
	labels, edges = [], []
	for _ in range(n):
		order = len(labels)
		parts = [1, 2, 3]
		kind = rng.random()
		if kind < 0.02:
			parts[2] = 6
		elif kind < 0.04:
			parts.pop()
		elif kind < 0.2:
			parts.append(rng.choice([4, 4, 4, 5]))
		labels += [0, *parts]
		edges += [UndirectedEdge({order, order + 1 + i}) for i in range(len(parts))]
	return Graph(len(labels), edges, labels, Alphabets(7, 0, 0))


def network(n: int) -> Graph:
	rng = random.Random(f"network-{n}")
	labels = [[rng.randrange(4)] for _ in range(n)]
	return Graph(n, simple(rng, n, 2 * n).edges, labels, Alphabets(4, 0, 0))


GRAPHS: dict[str, tuple[Callable[[int], Graph], int]] = {
	"orders": (orders, 4),
	"network": (network, 3),
}
"""How to make each graph, and the largest pattern to mine."""


def timed(run: Callable[[], object], repeat: int) -> tuple[float, object]:
	times = []
	for _ in range(repeat):
		start = time.perf_counter()
		result = run()
		times.append(time.perf_counter() - start)
	return median(times), result


def measure(name: str, n: int, repeat: int) -> list[str]:
	make, size = GRAPHS[name]
	data = make(n)
	mining, result = timed(lambda: mine(data, max_size=size), 1)
	norm = next(p.graph for p in result.patterns if p.graph.num_edges())

	def search(**options):
		return timed(lambda: find_anomalies(data, norm, limit=LIMIT, **options), repeat)

	near = ("changed", "missing")
	instances, found = timed(
		lambda: searches.search(data, norm, 0, False, False, LIMIT), repeat
	)
	one, few = search(kinds=near)
	two, more = search(kinds=near, max_changes=2)
	extra, extras = search(kinds="extra")
	cells = [f"`{name}`", f"{data.num_vertices:,}", f"{found.num_instances:,}"]
	cells += [f"{x:.2g}" for x in (mining, instances, one, two, extra)]
	counts = (few.anomalies, more.anomalies, extras.extras)
	return cells + [f"{len(x):,}" for x in counts]


def main() -> None:
	parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
	parser.add_argument(
		"--graphs", nargs="+", choices=list(GRAPHS), default=list(GRAPHS)
	)
	parser.add_argument("--sizes", nargs="+", type=int, default=[100, 1_000, 5_000])
	parser.add_argument("--repeat", type=int, default=3)
	args = parser.parse_args()
	backend = _backend.active().__name__.rsplit("_", 1)[1]
	print(f"The {'C++' if backend == 'cpp' else 'Python'} backend:\n")
	header = ("Graph", "Vertices", "Places with the norm", "mine", "instances")
	header += ("1 change", "2 changes", "extra")
	header += ("Found, 1 change", "Found, 2 changes", "Found, extra")
	print("| " + " | ".join(header) + " |")
	print("|" + " --- |" * len(header))
	for name in args.graphs:
		for n in args.sizes:
			print("| " + " | ".join(measure(name, n, args.repeat)) + " |", flush=True)


if __name__ == "__main__":
	main()

"""The instance file format (``.instances``).

An instance file lists instances of a pattern in a data graph, one per line::

	itgm instances 1
	i 0 1 2 3 : 1 2 3 4
	i 7 8 9 10 : 10 11 12 13

After ``i`` come the data vertices that play pattern vertices ``0, 1, 2, ...``,
then ``:`` and the data edges that play pattern edges ``0, 1, 2, ...``. Vertices
and edges are numbered from 0, in the order of the graph files. The ``:`` and the
edges can be left out if only one choice of edges fits. ``#`` starts a comment;
blank lines are ignored.

In a file about a collection of graphs, a line ``graph I`` says that the instances
after it are in graph ``I`` of the collection, counting from 0. Vertices and edges are
numbered within that graph::

	itgm instances 1
	graph 0
	i 0 1 2 : 0 1 2
	graph 3
	i 4 2 3 : 5 1 2
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from itgm.compression.find import _complete, _Matcher
from itgm.compression.instances import Instance, check_instances
from itgm.errors import CompressionError, GraphError
from itgm.graphs import Graph
from itgm.io._text import Dest, Location, Source, open_dest, open_source, parse_int

HEADER = "itgm instances 1"


def read_instances(source: Source, data: Graph, pattern: Graph) -> list[Instance]:
	"""Read the instances of ``pattern`` in ``data`` from an ``.instances`` file.

	Edges that the file leaves out are filled in. Each instance is checked by
	itself, so instances may overlap. Raises :class:`~itgm.errors.FormatError`,
	naming the line, for one that is not an instance.
	"""
	return _read(source, (data,), pattern, collection=False)[0]


def read_collection_instances(
	source: Source, data: Sequence[Graph], pattern: Graph
) -> list[list[Instance]]:
	"""Read the instances of ``pattern`` in each graph of a collection from an
	``.instances`` file with ``graph`` lines, as :func:`read_instances` reads those of
	one graph."""
	return _read(source, data, pattern, collection=True)


def _read(
	source: Source, data: Sequence[Graph], pattern: Graph, collection: bool
) -> list[list[Instance]]:
	matchers: dict[int, _Matcher] = {}
	out: list[list[Instance]] = [[] for _ in data]
	at = None if collection else 0
	with open_source(source) as (f, name):
		loc = Location(name)
		seen_header = False
		for number, raw in enumerate(f, 1):
			loc.line = number
			tokens = raw.split("#", 1)[0].replace(":", " : ").split()
			if not tokens:
				continue
			if not seen_header:
				if tokens != HEADER.split():
					raise loc.error(
						f"expected the header {HEADER!r}, got {raw.strip()!r}"
					)
				seen_header = True
				continue
			key, args = tokens[0], tokens[1:]
			if key == "graph":
				if not collection:
					raise loc.error("the instances are in a collection, not one graph")
				if len(args) != 1:
					raise loc.error("expected 'graph' and a graph's number")
				at = parse_int(args[0], loc, "a graph")
				if at >= len(data):
					raise loc.error(
						f"graph {at} does not exist; the data has {len(data)}"
					)
				continue
			if key != "i":
				raise loc.error(f"unknown line type {key!r}")
			if at is None:
				raise loc.error("a 'graph' line must come before the first instance")
			if at not in matchers:
				matchers[at] = _Matcher(data[at], pattern)
			out[at].append(_instance(args, loc, data[at], pattern, matchers[at]))
		if not seen_header:
			raise loc.error(f"the file is empty; expected the header {HEADER!r}", 0)
	return out


def _instance(
	args: list[str], loc: Location, data: Graph, pattern: Graph, matcher: _Matcher
) -> Instance:
	"""The instance on a line, given what comes after ``i``."""
	edges = None
	if ":" in args:
		at = args.index(":")
		args, rest = args[:at], args[at + 1 :]
		if not rest:
			raise loc.error("':' must be followed by at least one edge")
		edges = [parse_int(t, loc, "an edge") for t in rest]
	vertices = [parse_int(t, loc, "a vertex") for t in args]
	for v in vertices:
		if v >= data.num_vertices:
			raise loc.error(
				f"vertex {v} does not exist; the data has {data.num_vertices}"
			)
	try:
		if edges is None:
			instance = _complete(matcher, vertices)
		else:
			instance = Instance(vertices, edges)
		check_instances(data, pattern, (instance,), matcher.type)
	except CompressionError as exc:
		text = str(exc).removeprefix("instance 0: ").removeprefix("instance 0 ")
		raise loc.error(text) from None
	return instance


def write_instances(instances: Iterable[Instance], dest: Dest) -> None:
	"""Write instances to an ``.instances`` file, with their edges."""
	_write([HEADER, *_lines(instances)], dest)


def write_collection_instances(
	instances: Iterable[Iterable[Instance]], dest: Dest
) -> None:
	"""Write the instances in each graph of a collection to an ``.instances`` file. A
	graph without any is left out."""
	lines = [HEADER]
	for i, some in enumerate(instances):
		found = _lines(some)
		if found:
			lines += [f"graph {i}", *found]
	_write(lines, dest)


def _lines(instances: Iterable[Instance]) -> list[str]:
	lines = []
	for x in instances:
		if not isinstance(x, Instance):
			raise GraphError(f"expected an Instance, got {x!r}")
		line = "i " + " ".join(map(str, x.vertices))
		if x.edges:
			line += " : " + " ".join(map(str, x.edges))
		lines.append(line)
	return lines


def _write(lines: list[str], dest: Dest) -> None:
	with open_dest(dest) as f:
		f.write("\n".join(lines) + "\n")

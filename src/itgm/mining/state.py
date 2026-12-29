"""What a search that extends one pattern at a time needs to go on later.

A results folder holds it in two files. ``search.itgm`` has the graphs of the patterns
that wait to be extended and of those that can still be among the best, by ID.
``search.txt`` has the rest, one line for each of:

===========================================  ======================================
Line                                         Meaning
===========================================  ======================================
``number``                                   the run number
``extended``, ``skipped``                    how many patterns were extended, and how
                                             many were left out
``starting``                                 only if the search was stopped before it
                                             had all the patterns that it starts from
``pattern SIZE COUNT MDL IMPORTANCE KEY``    a pattern that was found, by ID: its
                                             number of instances, its first score, its
                                             importance or ``-``, and the key of its
                                             smallest instance
``graphs COUNTS``                            only for a collection: in how many graphs
                                             each of those has an instance, by ID
``waiting IDS``                              the patterns to extend; those of a
                                             depth-first search in reverse order
``automorphisms ID / ... / ...``             the generators of the automorphisms of
                                             one of those, if they are known already
``best SIZE IDS``                            the patterns of a size that can be among
                                             the best, best first by the first score
``first ID L(H) L(D|H) OPTIMAL IMPORTANCE``  one of those with its first score, then
                                             ``/`` and its chosen instances
``second ID ...``                            the same with its second score, if it has
                                             one
``random STATE AT NEXT``                     a random search's number generator, where
                                             the walk is, and the next pattern
``start IDS``                                the single vertices and edges that a walk
                                             can start at
``open ID CHILDREN``                         a pattern that was extended, and where a
                                             walk can go from there
``lists NAME``                               a file with instances of these patterns
``checksum``                                 of ``search.itgm`` and of the lines above
===========================================  ======================================
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

from itgm.codes.permutations import Permutation
from itgm.compression import Instance
from itgm.graphs.graph import Graph
from itgm.mining.joined import Joined
from itgm.mining.result import MinedPattern, SizeCount

SEARCH, SEARCH_GRAPHS = "search.txt", "search.itgm"


@dataclass
class Known:
	"""A pattern to be extended."""

	number: int
	graph: Graph
	generators: list[Permutation] | None
	"""``None`` until they are needed, if they come from the canonical search."""


class Found(NamedTuple):
	"""A pattern that was found, by its first score."""

	size: int
	num_instances: int
	mdl: int | float
	importance: float | None
	smallest: tuple[int, ...]
	num_graphs: int = 1

	@property
	def rank(self) -> tuple:
		"""See :attr:`itgm.mining.search.Ranked.rank`."""
		return rank(self.mdl, self.size, self.importance, self.smallest)


def rank(
	mdl: int | float, size: int, importance: float | None, smallest: tuple[int, ...]
) -> tuple:
	key = (round(mdl, 6), size, smallest)
	return key if importance is None else (-float(f"{importance:.9g}"), *key)


@dataclass
class Walks:
	"""Where a random search is."""

	random: int
	"""The state of its number generator."""
	at: int | None
	next: int | None
	start: list[int]
	children: dict[int, list[int]]


@dataclass
class SearchState:
	"""See :mod:`~itgm.mining.state`."""

	uncompressed: int | float = 0
	sizes: tuple[SizeCount, ...] = ()
	found: Sequence[Found] = ()
	"""Every pattern, by ID."""
	waiting: Sequence[Known] = ()
	best: Sequence[Sequence[tuple[MinedPattern, MinedPattern | None]]] = ()
	"""For each size, the patterns that can be among the best, with their first and,
	if they have one, second score."""
	extended: int = 0
	skipped: int = 0
	walks: Walks | None = None
	patterns: list[MinedPattern] = field(default_factory=list)
	"""Every pattern by its first score, and the steps between them, if the extension
	graph is wanted. They are in the files of the result."""
	links: list[tuple[int, int]] = field(default_factory=list)
	starting: bool = False
	"""Whether some of the patterns that the search starts from are still missing."""

	@property
	def graphs(self) -> dict[int, Graph]:
		"""The graphs for ``search.itgm``."""
		graphs = {x.number: x.graph for x in self.waiting}
		graphs.update((p.id, p.graph) for size in self.best for p, _ in size)
		return dict(sorted(graphs.items()))


def _numbers(xs: Iterable[int]) -> str:
	return " ".join(map(str, xs))


def _or_none(x: object) -> str:
	return "-" if x is None else repr(x)


def _scored(p: MinedPattern) -> str:
	head = f"{p.id} {p.pattern_length!r} {p.data_length!r} {int(p.optimal)} "
	rows = (_numbers((*x.vertices, *x.edges)) for x in p.instances)
	return " / ".join([head + _or_none(p.importance), *rows])


def state_lines(
	state: SearchState, lists: Iterable[str], collection: bool = False
) -> list[tuple[str, object]]:
	"""The lines of ``search.txt`` after the run number."""
	lines: list[tuple[str, object]] = [
		("extended", state.extended),
		("skipped", state.skipped),
	]
	if state.starting:
		lines.append(("starting", ""))
	for x in state.found:
		head = f"{x.size} {x.num_instances} {x.mdl!r} {_or_none(x.importance)}"
		lines.append(("pattern", f"{head} {_numbers(x.smallest)}"))
	if collection:
		lines.append(("graphs", _numbers(x.num_graphs for x in state.found)))
	lines.append(("waiting", _numbers(x.number for x in state.waiting)))
	for x in state.waiting:
		if x.generators is not None:
			rows = [str(x.number), *map(_numbers, x.generators)]
			lines.append(("automorphisms", " / ".join(rows)))
	for size, shortlist in enumerate(state.best):
		lines.append(("best", _numbers((size, *(p.id for p, _ in shortlist)))))
		for first, second in shortlist:
			lines.append(("first", _scored(first)))
			if second is not None:
				lines.append(("second", _scored(second)))
	if (walks := state.walks) is not None:
		at = " ".join("-" if x is None else str(x) for x in (walks.at, walks.next))
		lines.append(("random", f"{walks.random} {at}"))
		lines.append(("start", _numbers(walks.start)))
		for number, children in sorted(walks.children.items()):
			lines.append(("open", _numbers((number, *children))))
	lines += [("lists", name) for name in lists]
	return lines


def parse_state(
	lines: Sequence[tuple[str, str]],
	read_graphs: Callable[[], Sequence[Graph]],
	uncompressed: int | float,
	sizes: tuple[SizeCount, ...],
	theoretical: bool,
	joined: Joined,
) -> tuple[SearchState, list[str]]:
	"""The state that :func:`state_lines` wrote, and the names of the files with
	instances. ``read_graphs`` gives the graphs of ``search.itgm``, which has none if it
	is not called. Raises ``KeyError``, ``ValueError`` or ``IndexError`` if the lines
	are damaged."""
	bits = float if theoretical else int

	def integers(text: str) -> list[int]:
		return list(map(int, text.split()))

	def optional(text: str, kind: type) -> object:
		return None if text == "-" else kind(text)

	values = dict(lines)
	state = SearchState(uncompressed, sizes)
	state.extended, state.skipped = int(values["extended"]), int(values["skipped"])
	state.starting = "starting" in values
	found, names, scores = [], [], {"first": {}, "second": {}}
	generators: dict[int, list[Permutation]] = {}
	shortlists: list[list[int]] = []
	children: dict[int, list[int]] = {}
	for key, value in lines:
		if key == "pattern":
			size, count, mdl, importance, *smallest = value.split()
			found.append(
				Found(
					int(size),
					int(count),
					bits(mdl),
					optional(importance, float),
					tuple(map(int, smallest)),
				)
			)
		elif key == "automorphisms":
			first, *rows = value.split(" / ")
			generators[int(first)] = [tuple(integers(row)) for row in rows]
		elif key == "best":
			size, *numbers = integers(value)
			if size != len(shortlists):
				raise ValueError(value)
			shortlists.append(numbers)
		elif key in scores:
			head, *rows = value.split(" / ")
			scores[key][int(head.split()[0])] = head.split()[1:], rows
		elif key == "open":
			number, *rest = integers(value)
			children[number] = rest
		elif key == "lists":
			names.append(value)
	if len(joined) > 1:
		counts = integers(values["graphs"])
		found = [x._replace(num_graphs=n) for x, n in zip(found, counts, strict=True)]
	state.found = found
	waiting = integers(values["waiting"])
	ids = sorted({*waiting, *(x for numbers in shortlists for x in numbers)})
	graphs = read_graphs() if ids else ()
	if len(ids) != len(graphs):
		raise ValueError(f"{len(ids)} graphs are needed, not {len(graphs)}")
	by_id = dict(zip(ids, graphs, strict=True))
	state.waiting = [
		Known(number, by_id[number], generators.get(number)) for number in waiting
	]

	def scored(number: int, score: tuple[list[str], list[str]]) -> MinedPattern:
		(pattern_length, data_length, optimal, importance), rows = score
		x, graph = found[number], by_id[number]
		n = graph.num_vertices
		return MinedPattern(
			id=number,
			graph=graph,
			size=x.size,
			pattern_length=bits(pattern_length),
			data_length=bits(data_length),
			uncompressed=uncompressed,
			num_instances=x.num_instances,
			optimal=bool(int(optimal)),
			instances=tuple(
				Instance._of(tuple(row[:n]), tuple(row[n:]))
				for row in map(integers, rows)
			),
			importance=optional(importance, float),
			num_graphs=x.num_graphs,
			joined=joined,
		)

	first, second = scores["first"], scores["second"]
	state.best = [
		[
			(
				scored(x, first[x]),
				scored(x, second[x]) if x in second else None,
			)
			for x in numbers
		]
		for numbers in shortlists
	]
	if "random" in values:
		random, at, next_ = values["random"].split()
		state.walks = Walks(
			int(random),
			optional(at, int),
			optional(next_, int),
			integers(values["start"]),
			children,
		)
	return state, names


def with_first_scores(
	patterns: Iterable[MinedPattern], state: SearchState
) -> list[MinedPattern]:
	"""Every pattern by its first score, given those that count."""
	first = {p.id: p for shortlist in state.best for p, _ in shortlist}
	return [first.get(p.id, p) for p in patterns]

"""Compressing a collection of graphs by one pattern, and L(D | H).

The pattern is sent once. Each graph is then either compressed by its own disjoint
instances of the pattern, or sent with the ordinary graph code, whichever helps. A
list at the start says which graphs are compressed. See "Collections of Graphs" in
docs/theory/compression.md for why the list is worth its bits.

The codeword of N graphs is, in order:

1. in the lossless modes, the *collection header*: which features of the declared
   type the graphs really use (see :func:`used_type`). Everything after it is coded
   with that type;
2. how many graphs are compressed, in U_(N+1), and which ones, as a subset;
3. the codeword of each graph.

The receiver knows N. A collection of one graph has neither the header nor the
list: it is compressed exactly as that graph alone.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache

from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.codes.integers import uniform_decode, uniform_encode, uniform_length
from itgm.codes.subsets import subset_decode, subset_encode, subset_length
from itgm.compression.codeword import _read_compressed, encode_compressed
from itgm.compression.compress import compress
from itgm.compression.find import FIND_LIMIT, find_instances
from itgm.compression.instances import Instance, check_instances, check_pattern
from itgm.compression.length import Score, compressed_length
from itgm.compression.scheme import Mode
from itgm.compression.select import (
	Method,
	Objective,
	_enum,
	select_instances,
)
from itgm.errors import CompressionError, DecodeError, GraphError
from itgm.graphs.dataset import Dataset
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, Part

Graphs = Dataset | Sequence[Graph]

_FLAGS = ("loops", "hyper", "multi")
_LABELINGS = tuple((part, f"{part.value}_labeling") for part in Part)
_DIRECTEDNESS = (Directedness.UNDIRECTED, Directedness.DIRECTED, Directedness.MIXED)


@dataclass(frozen=True)
class CollectionSelection:
	"""The result of :func:`select_in_collection`."""

	instances: tuple[tuple[Instance, ...], ...]
	"""The chosen instances in each graph, which are disjoint; none in a graph that is
	not compressed."""
	compressed: tuple[int, ...]
	"""The graphs to compress, in increasing order. One of them can be without
	instances, when a list with that graph on it is shorter."""
	length: int | float
	""":math:`L(D \\mid H)` when compressing by them, in bits."""
	method: Method
	"""The weakest method that found the instances of a graph (never ``AUTO``)."""
	optimal: bool
	"""Whether they are proven to be a best choice for the objective."""


# -- the type of a collection -------------------------------------------------------


def check_labels(graphs: Iterable[Graph]) -> None:
	"""Raise :class:`~itgm.errors.GraphError` if a part is labeled in some of the
	graphs and unlabeled in others, which no type allows."""
	first: dict[tuple[Part, bool], int] = {}
	for i, g in enumerate(graphs):
		t = g.minimal_type()
		present = {Part.VERTEX} | {e.part for e in g.edges}
		for part in present:
			first.setdefault((part, t.labeling(part) is not Labeling.NONE), i)
	for part in Part:
		if (part, True) in first and (part, False) in first:
			what = "vertices" if part is Part.VERTEX else f"{part.value} edges"
			raise GraphError(
				f"the {what} of graph {first[part, True]} are labeled, but those of "
				f"graph {first[part, False]} are not, so no graph type fits both"
			)


def used_type(data: Dataset, data_type: GraphType) -> GraphType:
	"""``data_type`` without the features that no graph of ``data`` uses: what the
	collection header sends.

	A multi-labeled part becomes single-labeled if no element has more labels, and a
	part that the directedness then rules out becomes unlabeled.
	"""
	m = data.minimal_type()
	lowered: dict = {
		name: getattr(data_type, name) and getattr(m, name) for name in _FLAGS
	}
	if data_type.directedness is Directedness.MIXED:
		lowered["directedness"] = m.directedness
	for _, name in _LABELINGS:
		if getattr(data_type, name) is Labeling.MULTI:
			multi = getattr(m, name) is Labeling.MULTI
			lowered[name] = Labeling.MULTI if multi else Labeling.SINGLE
	return _without_absent_labels(replace(data_type, **lowered))


def _without_absent_labels(t: GraphType) -> GraphType:
	if t.directedness is Directedness.UNDIRECTED:
		return replace(t, directed_labeling=Labeling.NONE)
	if t.directedness is Directedness.DIRECTED:
		return replace(t, undirected_labeling=Labeling.NONE)
	return t


def _questions(data_type: GraphType) -> list[str]:
	"""The features that the header sends one bit about, in order."""
	return [name for name in _FLAGS if getattr(data_type, name)] + [
		name for _, name in _LABELINGS if getattr(data_type, name) is Labeling.MULTI
	]


def _header_length(data_type: GraphType, theoretical: bool) -> int | float:
	length = len(_questions(data_type))
	if data_type.directedness is Directedness.MIXED:
		length += uniform_length(len(_DIRECTEDNESS), theoretical)
	return length


def _encode_header(writer: BitWriter, data_type: GraphType, used: GraphType) -> None:
	if data_type.directedness is Directedness.MIXED:
		number = _DIRECTEDNESS.index(used.directedness)
		uniform_encode(writer, number, len(_DIRECTEDNESS))
	for name in _questions(data_type):
		value = getattr(used, name)
		writer.write(int(value is True or value is Labeling.MULTI), 1)


def _decode_header(reader: BitReader, data_type: GraphType) -> GraphType:
	read: dict = {}
	if data_type.directedness is Directedness.MIXED:
		number = uniform_decode(reader, len(_DIRECTEDNESS))
		read["directedness"] = _DIRECTEDNESS[number]
	for name in _questions(data_type):
		yes = bool(reader.read(1))
		if name not in _FLAGS:
			yes = Labeling.MULTI if yes else Labeling.SINGLE
		read[name] = yes
	return _without_absent_labels(replace(data_type, **read))


# -- the list of compressed graphs --------------------------------------------------


@lru_cache(maxsize=16)
def _list_lengths(n: int, theoretical: bool) -> tuple[int | float, ...]:
	"""The bits of the list when 0, 1, ..., n of n graphs are compressed."""
	count = uniform_length(n + 1, theoretical)
	return tuple(count + subset_length(n, m, theoretical) for m in range(n + 1))


def list_length(n: int, m: int, theoretical: bool = False) -> int | float:
	"""The bits that say which ``m`` of ``n`` graphs are compressed. A single graph
	needs none."""
	if not 0 <= m <= n:
		raise CompressionError(f"cannot compress {m} of {n} graphs")
	return 0 if n == 1 else _list_lengths(n, theoretical)[m]


def _choose_graphs(
	n: int,
	plain: int | float,
	candidates: Iterable[tuple[int, int | float, int]],
	theoretical: bool,
	forced: Collection[int] = (),
) -> tuple[int, ...]:
	"""The graphs to compress so that everything together is shortest.

	There are ``n`` graphs, whose lengths with the ordinary code add up to ``plain``.
	``candidates`` are the graphs that can be compressed, each with the bits that this
	saves and its number of chosen instances. Those in ``forced`` are always compressed.

	Only the number of listed graphs changes the length of the list, so for each number
	the best choice is the graphs that save the most.
	"""
	lists = _list_lengths(n, theoretical)
	order = sorted(
		(i not in forced, -round(saved, 6), -count, i) for i, saved, count in candidates
	)
	length, instances = plain, 0
	best, size = None, 0
	for m in range(len(order) + 1):
		if m:
			_, less, fewer, _ = order[m - 1]
			length += less
			instances -= fewer
		if m < len(forced):
			continue
		score = Objective.LENGTH.score(instances, length + lists[m])
		if best is None or score < best:
			best, size = score, m
	return tuple(sorted(i for *_, i in order[:size]))


# -- arguments ----------------------------------------------------------------------


def _dataset(data: Graphs) -> Dataset:
	if not isinstance(data, Dataset):
		data = Dataset(list(data))
	check_labels(data)
	return data


class _Collection:
	"""The checked arguments that every function here shares."""

	def __init__(
		self,
		data: Graphs,
		pattern: Graph,
		mode: Mode | str,
		graph_type: GraphType | None,
		config: CodeConfig | None,
		theoretical: bool,
	) -> None:
		self.data = _dataset(data)
		self.pattern, self.mode = pattern, Mode.of(mode)
		self.config, self.theoretical = config or CodeConfig(), theoretical
		self.single = len(self.data) == 1
		self.declared = self.data.minimal_type() if graph_type is None else graph_type
		self.data.validate(self.declared)
		check_pattern(pattern, self.data[0], self.declared)
		self.type = self.declared
		self.header: int | float = 0
		if self.mode.lossless and not self.single:
			self.type = used_type(self.data, self.declared)
			self.header = _header_length(self.declared, theoretical)
		self.code = GraphCode(self.type, self.data.alphabets, self.config)
		# A pattern with a feature that no graph has occurs nowhere.
		self.fits = pattern.can_view_as(self.type)

	def plain(self) -> list[int | float]:
		"""The length of each graph with the ordinary code."""
		return [self.code.length(g, self.theoretical) for g in self.data]

	def compressed(self, i: int, instances: Sequence[Instance]) -> int | float:
		return compressed_length(
			self.data[i],
			self.pattern,
			instances,
			self.mode,
			self.type,
			self.config,
			self.theoretical,
			check=False,
		)

	def total(self, lengths: Iterable[int | float], m: int) -> int | float:
		n = len(self.data)
		start = self.header + list_length(n, m, self.theoretical)
		return sum(lengths, start)

	def given(
		self,
		instances: Sequence[Sequence[Instance]],
		compressed: Iterable[int] | None,
		check: bool,
	) -> tuple[list[tuple[Instance, ...]], tuple[int, ...]]:
		"""The instances of each graph and the graphs to compress."""
		lists = self.lists(instances)
		if self.single:
			chosen: tuple[int, ...] = (0,)
		elif compressed is None:
			chosen = tuple(i for i, x in enumerate(lists) if x)
		else:
			chosen = tuple(sorted(set(compressed)))
			if chosen and not 0 <= chosen[0] <= chosen[-1] < len(self.data):
				raise CompressionError(
					f"there is no graph {chosen[0] if chosen[0] < 0 else chosen[-1]}; "
					f"the collection has {len(self.data)}"
				)
			for i, x in enumerate(lists):
				if x and i not in chosen:
					raise CompressionError(
						f"graph {i} has instances, but is not to be compressed"
					)
		if chosen and not self.fits:
			raise CompressionError("the pattern does not occur in any graph")
		if check:
			for i, x in enumerate(lists):
				_in_graph(
					i, self, check_instances, self.data[i], self.pattern, x, self.type
				)
		return lists, chosen

	def lists(
		self, instances: Sequence[Sequence[Instance]]
	) -> list[tuple[Instance, ...]]:
		out = [tuple(x) for x in instances]
		if len(out) != len(self.data):
			raise CompressionError(
				f"{len(out)} lists of instances for {len(self.data)} graphs"
			)
		return out


def _in_graph(i: int, c: _Collection, call, *args, **kwargs):
	"""Call a function about graph ``i``, which errors then name."""
	try:
		return call(*args, **kwargs)
	except CompressionError as exc:
		if c.single:
			raise
		raise CompressionError(f"graph {i}: {exc}") from None


# -- the public functions -----------------------------------------------------------


def find_in_collection(
	data: Graphs, pattern: Graph, *, limit: int | None = FIND_LIMIT
) -> list[list[Instance]]:
	"""Every instance of ``pattern`` in each graph, as
	:func:`~itgm.compression.find.find_instances` lists them.

	``limit`` is for all graphs together. Raises
	:class:`~itgm.errors.CompressionError` if there are more, or if the pattern does not
	fit the type of the collection.
	"""
	data = _dataset(data)
	if len(data) == 1:
		return [find_instances(data[0], pattern, limit=limit)]
	check_pattern(pattern, data[0], data.minimal_type())
	out: list[list[Instance]] = []
	left = limit
	for g in data:
		# A graph without a feature of the pattern has no instance of it.
		if not pattern.can_view_as(g.minimal_type()):
			out.append([])
			continue
		try:
			out.append(find_instances(g, pattern, limit=left))
		except CompressionError as exc:
			if "more than" not in str(exc):
				raise
			raise CompressionError(
				f"the pattern has more than {limit} instances"
			) from None
		if left is not None:
			left -= len(out[-1])
	return out


def select_in_collection(
	data: Graphs,
	pattern: Graph,
	instances: Sequence[Iterable[Instance]],
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	check: bool = True,
	*,
	method: Method | str = Method.AUTO,
	objective: Objective | str = Objective.LENGTH,
	limit: int | None = None,
) -> CollectionSelection:
	"""Choose disjoint instances in each graph, and which graphs to compress.

	``instances`` has the instances of each graph, which may overlap. They are chosen
	in each graph by itself, as :func:`~itgm.compression.select.select_instances` does
	with the same arguments; ``limit`` is for each graph. Then the graphs are chosen
	that make :math:`L(D \\mid H)` shortest, which is always the best choice for the
	instances found. With the objective ``size``, every graph with an instance is
	compressed.
	"""
	c = _Collection(data, pattern, mode, graph_type, config, theoretical)
	lists = c.lists(instances)
	method = _enum(Method, method, "method")
	objective = _enum(Objective, objective, "objective")
	plain = c.plain()
	if not c.fits:
		if any(lists):
			raise CompressionError("the pattern does not occur in any graph")
		used = Method.GREEDY if method is Method.GREEDY else Method.EXACT
		return CollectionSelection(
			tuple(lists), (), c.total(plain, 0), used, used is Method.EXACT
		)
	chosen, lengths, methods = [], [], set()
	for i, (g, found) in enumerate(zip(c.data, lists, strict=True)):
		if not found and not c.single:
			chosen.append(())
			lengths.append(c.compressed(i, ()))
			continue
		s = _in_graph(
			i,
			c,
			select_instances,
			g,
			pattern,
			found,
			c.mode,
			c.type,
			c.config,
			theoretical,
			check,
			method=method,
			objective=objective,
			limit=limit,
		)
		chosen.append(s.instances)
		lengths.append(s.length)
		methods.add(s.method)
	if c.single:
		return CollectionSelection((chosen[0],), (0,), lengths[0], s.method, s.optimal)
	if method is Method.GREEDY:
		used = Method.GREEDY
	elif Method.SWAPS in methods or method is Method.SWAPS:
		used = Method.SWAPS
	else:
		used = Method.EXACT
	forced = {i for i, x in enumerate(chosen) if x and objective is Objective.SIZE}
	listed = _choose_graphs(
		len(plain),
		sum(plain),
		[(i, plain[i] - lengths[i], len(x)) for i, x in enumerate(chosen)],
		theoretical,
		forced,
	)
	on = set(listed)
	return CollectionSelection(
		tuple(x if i in on else () for i, x in enumerate(chosen)),
		listed,
		c.total((lengths[i] if i in on else x for i, x in enumerate(plain)), len(on)),
		used,
		used is Method.EXACT,
	)


def collection_length(
	data: Graphs,
	pattern: Graph,
	instances: Sequence[Sequence[Instance]],
	compressed: Iterable[int] | None = None,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	check: bool = True,
) -> int | float:
	""":math:`L(D \\mid H)` of a collection: the header, the list of compressed graphs,
	and every graph.

	``instances`` has the disjoint instances to compress each graph by, and
	``compressed`` says which graphs are compressed: by default, those with instances.
	"""
	c = _Collection(data, pattern, mode, graph_type, config, theoretical)
	return _length(c, *c.given(instances, compressed, check))


def _length(
	c: _Collection, lists: Sequence[Sequence[Instance]], chosen: tuple[int, ...]
) -> int | float:
	on = set(chosen)
	lengths = (
		_in_graph(i, c, c.compressed, i, lists[i])
		if i in on
		else c.code.length(g, c.theoretical)
		for i, g in enumerate(c.data)
	)
	return c.total(lengths, len(on))


def collection_score(
	data: Graphs,
	pattern: Graph,
	instances: Sequence[Sequence[Instance]],
	compressed: Iterable[int] | None = None,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	check: bool = True,
) -> Score:
	""":math:`L(H) + L(D \\mid H)` of a collection, with :math:`L(D)` for comparison.

	:math:`L(D)` is the length of every graph with the ordinary code. In the lossless
	modes it includes the collection header too, so that what the header saves does not
	count for the pattern.
	"""
	c = _Collection(data, pattern, mode, graph_type, config, theoretical)
	declared = GraphCode(c.declared, c.data.alphabets, c.config)
	return Score(
		pattern=declared.length(pattern, theoretical),
		data=_length(c, *c.given(instances, compressed, check)),
		uncompressed=sum(c.plain(), c.header),
	)


def encode_collection(
	data: Graphs,
	pattern: Graph,
	instances: Sequence[Sequence[Instance]],
	compressed: Iterable[int] | None = None,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	check: bool = True,
) -> Bits:
	"""The codeword of a compressed collection. Its length is
	:func:`collection_length`."""
	c = _Collection(data, pattern, mode, graph_type, config, False)
	lists, chosen = c.given(instances, compressed, check)
	writer = BitWriter()
	n, on = len(c.data), set(chosen)
	if not c.single:
		if c.mode.lossless:
			_encode_header(writer, c.declared, c.type)
		uniform_encode(writer, len(chosen), n + 1)
		subset_encode(writer, chosen, n)
	for i, g in enumerate(c.data):
		if i in on:
			made = _in_graph(
				i, c, compress, g, pattern, lists[i], c.mode, c.type, check=False
			)
			writer.write_bits(encode_compressed(made, c.config))
		else:
			c.code.encode_to(writer, g)
	return writer.bits()


def decode_collection(
	bits: Bits | str,
	count: int,
	pattern: Graph,
	data_type: GraphType,
	alphabets: Alphabets,
	config: CodeConfig | None = None,
	mode: Mode | str = Mode.LOSSLESS,
) -> list[Graph]:
	"""Rebuild the ``count`` graphs of a collection from a lossless codeword of
	:func:`encode_collection`, made in ``mode``.

	Each graph is isomorphic to the one it was made from, and they are in the same
	order.
	"""
	config, mode = config or CodeConfig(), Mode.of(mode)
	if not mode.lossless:
		raise CompressionError(f"{mode.value} compression is lossy")
	if isinstance(count, bool) or not isinstance(count, int) or count < 1:
		raise CompressionError(f"count must be an int >= 1, got {count!r}")
	reader = BitReader(bits)
	t, listed = data_type, {0}
	if count > 1:
		t = _decode_header(reader, data_type)
		m = uniform_decode(reader, count + 1)
		listed = set(subset_decode(reader, count, m))
	if listed and not pattern.can_view_as(t):
		raise DecodeError("a graph is compressed by a pattern that does not fit it")
	code = GraphCode(t, alphabets, config)
	graphs = [
		_read_compressed(reader, pattern, t, alphabets, config, mode)
		if i in listed
		else code.decode_from(reader)
		for i in range(count)
	]
	if not reader.at_end():
		raise DecodeError(f"{reader.remaining()} bits left after the codeword")
	return graphs

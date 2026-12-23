"""Attachments: what lossless compression adds to the non-collapsing graph.

The non-collapsing graph keeps every edge, but an edge at a ``Λ`` vertex no
longer says which vertices of the instance it was attached to. Lossless
compression sends that separately, after the compressed graph's codeword:

* **Ends.** For each edge of the compressed graph, in order, and each ``Λ``
  vertex on it (for a directed edge: each ``Λ`` vertex in its tail, then each
  in its head), in increasing vertex order: the set of pattern vertices the edge
  was attached to there. It is sent as its index among the ``N`` sets the data
  type allows at that end, in ``ceil(lg N)`` bits.
* **Extra labels.** For each ``Λ`` vertex in increasing order, and each pattern
  vertex and then each pattern edge in a multi-labeled part that lacks some of
  its part's ``a`` labels: one bit saying whether the instance's element has
  labels beyond the pattern element's. If it has ``e`` of them, ``e - 1`` follows
  in ``ceil(lg a)`` bits and then their rank among the ``C(a, e)`` sets of that
  size, in ``ceil(lg C(a, e))`` bits.

What the data contains, not its declared type, sets the choices below; the
receiver learns it from the header (see :mod:`~itgm.compression.header`).

How many sets an end allows (``N``): ``S`` is a non-empty set of the ``p``
pattern vertices, of a size from ``lo`` to ``hi``, and ``N`` is the sum of
``C(p, s)`` over those sizes. Without hyperedges, an undirected edge has at most
two vertices, so an end on an edge between two vertices has ``s = 1`` and a loop
on a ``Λ`` vertex has ``s`` from 1 (or 2 if the data has no loops) to 2; each
end of a directed edge has ``s = 1``. With hyperedges, ``s`` runs from 1 to
``p`` (from 2 for an undirected loop if the data has no loops).

Both sides know the compressed graph before the attachments, so the ends need
no labels and can never be ambiguous, even on an edge between two instances.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from math import comb

from itgm.codes.bits import BitReader, BitWriter
from itgm.codes.integers import ceil_lg
from itgm.codes.subsets import (
	ceil_lg_binomial,
	lg_binomial,
	rank_subset,
	unrank_subset,
)
from itgm.compression.scheme import Scheme
from itgm.errors import CompressionError, DecodeError
from itgm.graphs.edges import UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.labels import Part

End = tuple[tuple[int, frozenset[int]], ...]
"""The ``Λ`` vertices on one side of an edge, each with its pattern vertices,
sorted by vertex."""


@dataclass(frozen=True)
class Attachments:
	"""The attachments of a compressed graph (see the module docstring).

	``ends[j]`` is one :data:`End` for undirected edge ``j`` of the compressed
	graph, and two (tail, head) for a directed edge. ``extra[v]`` is, for ``Λ``
	vertex ``v``, the labels each pattern vertex and then each pattern edge had
	beyond the pattern's, as a tuple of frozensets.
	"""

	ends: tuple[tuple[End, ...], ...]
	extra: dict[int, tuple[frozenset[int], ...]]

	def __hash__(self) -> int:
		return hash((self.ends, tuple(sorted(self.extra.items()))))

	def renumbered(self, vertex_order, edge_order) -> Attachments:
		"""These attachments after :func:`~itgm.codes.canonical.relabel`
		with the same orders."""
		new = {v: i for i, v in enumerate(vertex_order)}
		ends = tuple(
			tuple(
				tuple(sorted((new[v], ports) for v, ports in side))
				for side in self.ends[e]
			)
			for e in edge_order
		)
		return Attachments(ends, {new[v]: x for v, x in self.extra.items()})


def lam_vertices(graph: Graph, scheme: Scheme) -> list[int]:
	"""The ``Λ`` vertices of a compressed graph, in order."""
	lam = frozenset({scheme.lam})
	return [v for v, labels in enumerate(graph.vertex_labels) if labels == lam]


def end_sizes(scheme: Scheme, part: Part, size: int) -> tuple[int, int]:
	"""The smallest and largest number of pattern vertices at one end.

	``size`` is the number of vertices of the compressed edge (undirected) or
	is ignored (directed).
	"""
	p = scheme.pattern.num_vertices
	t = scheme.content
	if part is Part.DIRECTED:
		lo, hi = 1, (p if t.hyper else 1)
	elif t.hyper:
		lo, hi = 1, p
	elif size >= 2:
		lo, hi = 1, 1
	else:
		lo, hi = 1, 2
	if part is Part.UNDIRECTED and size == 1 and not t.loops:
		lo = 2
	hi = min(hi, p)
	return min(lo, hi), hi


def choices(p: int, lo: int, hi: int) -> int:
	"""``N``: the number of sets of ``lo`` to ``hi`` of ``p`` pattern vertices."""
	return sum(comb(p, s) for s in range(lo, hi + 1))


def _index(ports: frozenset[int], p: int, lo: int, hi: int) -> int:
	s = len(ports)
	if not lo <= s <= hi:
		raise CompressionError(f"an end with {s} pattern vertices is not allowed")
	return choices(p, lo, s - 1) + rank_subset(ports, p)


def _ports(index: int, p: int, lo: int, hi: int) -> frozenset[int]:
	for s in range(lo, hi + 1):
		c = comb(p, s)
		if index < c:
			return frozenset(unrank_subset(index, p, s))
		index -= c
	raise DecodeError("an attachment index is out of range")


def _bits(n: int, theoretical: bool) -> int | float:
	return math.log2(n) if theoretical else ceil_lg(n)


def ends_length(
	scheme: Scheme, edges: Iterable[tuple[object, tuple[End, ...]]], theoretical: bool
) -> int | float:
	"""The bits for the ends of ``edges``, given as ``(edge, ends)`` pairs."""
	p = scheme.pattern.num_vertices
	total: int | float = 0.0 if theoretical else 0
	for edge, sides in edges:
		size = len(edge.vertices) if edge.part is Part.UNDIRECTED else 0
		n = choices(p, *end_sizes(scheme, edge.part, size))
		if n > 1:
			total += sum(len(side) for side in sides) * _bits(n, theoretical)
	return total


def _missing(scheme: Scheme) -> list[tuple[int, ...]]:
	"""For each pattern vertex and then edge: the labels it lacks, in order
	(none for an element of a part that is not multi-labeled)."""
	h, a = scheme.pattern, scheme.alphabets
	out = []
	for s in h.vertex_labels:
		multi = scheme.multi_labeled(Part.VERTEX)
		out.append(tuple(x for x in range(a.vertex) if x not in s) if multi else ())
	for e in h.edges:
		multi = scheme.multi_labeled(e.part)
		size = a.size(e.part)
		out.append(tuple(x for x in range(size) if x not in e.labels) if multi else ())
	return out


def extra_length(
	scheme: Scheme,
	extra: Iterable[tuple[frozenset[int], ...]],
	instances: int,
	theoretical: bool,
) -> int | float:
	"""The bits of the extra labels of ``instances`` instances, of which those
	with any extra labels are listed in ``extra``."""
	missing = _missing(scheme)
	total: int | float = instances * sum(1 for m in missing if m)
	for sets in extra:
		for labels, m in zip(sets, missing, strict=True):
			if labels:
				a = len(m)
				total += _bits(a, theoretical) + (
					lg_binomial(a, len(labels))
					if theoretical
					else ceil_lg_binomial(a, len(labels))
				)
	return total


def encode_attachments(
	writer: BitWriter, graph: Graph, attachments: Attachments, scheme: Scheme
) -> None:
	"""Write the attachments of ``graph`` (see the module docstring)."""
	p = scheme.pattern.num_vertices
	for edge, sides in zip(graph.edges, attachments.ends, strict=True):
		size = len(edge.vertices) if isinstance(edge, UndirectedEdge) else 0
		lo, hi = end_sizes(scheme, edge.part, size)
		n = choices(p, lo, hi)
		for side in sides:
			for _v, ports in side:
				writer.write(_index(ports, p, lo, hi), ceil_lg(n))
	missing = _missing(scheme)
	for v in lam_vertices(graph, scheme):
		extra = attachments.extra.get(v, ())
		for j, labels in enumerate(missing):
			if not labels:
				continue
			have = extra[j] if extra else frozenset()
			writer.write(int(bool(have)), 1)
			if have:
				a = len(labels)
				writer.write(len(have) - 1, ceil_lg(a))
				ranks = [labels.index(x) for x in have]
				writer.write(rank_subset(ranks, a), ceil_lg_binomial(a, len(have)))


def decode_attachments(reader: BitReader, graph: Graph, scheme: Scheme) -> Attachments:
	"""Read the attachments of ``graph`` written by :func:`encode_attachments`."""
	p = scheme.pattern.num_vertices
	lams = lam_vertices(graph, scheme)
	is_lam = set(lams)
	ends = []
	for edge in graph.edges:
		if isinstance(edge, UndirectedEdge):
			sides = (edge.vertices,)
			lo, hi = end_sizes(scheme, Part.UNDIRECTED, len(edge.vertices))
		else:
			sides = (edge.tail, edge.head)
			lo, hi = end_sizes(scheme, Part.DIRECTED, 0)
		n = choices(p, lo, hi)
		edge_ends = []
		for side in sides:
			end = []
			for v in sorted(side):
				if v in is_lam:
					index = reader.read(ceil_lg(n))
					if index >= n:
						raise DecodeError("an attachment index is out of range")
					end.append((v, _ports(index, p, lo, hi)))
			edge_ends.append(tuple(end))
		ends.append(tuple(edge_ends))
	missing = _missing(scheme)
	extra = {}
	for v in lams:
		sets = []
		for labels in missing:
			have: frozenset[int] = frozenset()
			if labels and reader.read(1):
				a = len(labels)
				e = reader.read(ceil_lg(a)) + 1
				if e > a:
					raise DecodeError("too many extra labels")
				rank = reader.read(ceil_lg_binomial(a, e))
				if rank >= comb(a, e):
					raise DecodeError("an extra-labels rank is out of range")
				have = frozenset(labels[x] for x in unrank_subset(rank, a, e))
			sets.append(have)
		if any(sets):
			extra[v] = tuple(sets)
	return Attachments(tuple(ends), extra)

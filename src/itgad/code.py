"""Codes for the changes that turn the norm into what is in the data.

They are an addition to GBAD, which counts changes instead. Sender and receiver know the
norm and the data's type and alphabets.

The codeword of a near match (:class:`ChangeCode`) has:

1. the number of missing edges, plus 1, in Elias delta, and which edges they are, as a
   subset of the norm's edges;
2. the number of changed labels, plus 1, in Elias delta, and which labels they are, as a
   subset of the labels on what is left of the norm (its vertices first, then its
   edges, each with its labels in order);
3. for each changed label in a single-labeled part, which of the other labels of the
   alphabet is there instead, in a fixed-length code. In a multi-labeled part a label
   can only be missing, so nothing is sent.

The missing vertices are those that have lost every edge, so they are not sent.

A near match has at least one change, so none of these codewords starts with ``11``, for
no missing edge and no changed label. The codeword of an extra edge (:class:`ExtraCode`)
starts with it, and then has:

1. in a mixed graph, one bit for whether the edge is directed;
2. how many of its vertices are the norm's, in Elias delta, and which, as a subset;
3. the number of new vertices, plus 1, in Elias delta;
4. for a directed edge, the role of each of its vertices, the norm's first: tail, head
   or, in a type with loops, both, in a fixed-length code;
5. the edge's labels, and then those of each new vertex: one label in a fixed-length
   code, or how many there are in Elias delta and then which, as a subset.
"""

from __future__ import annotations

from collections.abc import Sequence

from itgad.changes import Change, ChangeKind
from itgad.errors import AnomalyError
from itgad.extra import Attachment
from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.codes.integers import (
	delta_decode,
	delta_encode,
	delta_length,
	uniform_decode,
	uniform_encode,
	uniform_length,
)
from itgm.codes.subsets import subset_decode, subset_encode, subset_length
from itgm.errors import DecodeError
from itgm.graphs.edges import MEMBER, TAIL
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, Part


class ChangeCode:
	"""The code for changes to one norm, in data of one type with these alphabets."""

	def __init__(
		self, norm: Graph, graph_type: GraphType, alphabets: Alphabets
	) -> None:
		self.norm, self.graph_type, self.alphabets = norm, graph_type, alphabets

	def _kept(self, missing: set[int]) -> list[bool]:
		"""Whether each vertex still has an edge without the ``missing`` ones."""
		return [
			any(k not in missing for k in self.norm.incident_edges(x))
			for x in range(self.norm.num_vertices)
		]

	def _slots(self, missing: set[int]) -> list[tuple[ChangeKind, int, int, Part]]:
		"""The labels that are left without the ``missing`` edges."""
		norm = self.norm
		slots = []
		for x, kept in enumerate(self._kept(missing)):
			if kept:
				for label in sorted(norm.vertex_labels[x]):
					slots.append((ChangeKind.VERTEX_LABEL, x, label, Part.VERTEX))
		for k, edge in enumerate(norm.edges):
			if k not in missing:
				for label in sorted(edge.labels):
					slots.append((ChangeKind.EDGE_LABEL, k, label, edge.part))
		return slots

	def _others(self, part: Part) -> int | None:
		"""How many labels can stand in for one of ``part``, if one has to."""
		if self.graph_type.labeling(part) is Labeling.MULTI:
			return None
		return self.alphabets.size(part) - 1

	def _split(self, changes: Sequence[Change]):
		"""The missing edges, how many labels there are, and the changed ones as
		``(slot, the label's place among the others, how many others)``."""
		missing = {c.where for c in changes if c.kind is ChangeKind.MISSING_EDGE}
		slots = self._slots(missing)
		place = {slot[:3]: i for i, slot in enumerate(slots)}
		changed = []
		for c in changes:
			if c.kind in (ChangeKind.VERTEX_LABEL, ChangeKind.EDGE_LABEL):
				i = place.get((c.kind, c.where, c.label))
				if i is None:
					raise AnomalyError(f"the norm has no such label left: {c}")
				others = self._others(slots[i][3])
				if (others is None) != (c.found is None) or c.found == c.label:
					raise AnomalyError(f"the label found does not fit the type: {c}")
				if others is None:
					changed.append((i, 0, 1))
				else:
					changed.append((i, c.found - (c.found > c.label), others))
		return missing, len(slots), sorted(changed)

	def length(
		self, changes: Sequence[Change], theoretical: bool = False
	) -> int | float:
		"""The length of the codeword of ``changes``, in bits."""
		missing, slots, changed = self._split(changes)
		return (
			delta_length(len(missing) + 1)
			+ subset_length(self.norm.num_edges(), len(missing), theoretical)
			+ delta_length(len(changed) + 1)
			+ subset_length(slots, len(changed), theoretical)
			+ sum([uniform_length(others, theoretical) for _, _, others in changed])
		)

	def encode(self, changes: Sequence[Change]) -> Bits:
		"""The codeword of ``changes``."""
		missing, slots, changed = self._split(changes)
		w = BitWriter()
		delta_encode(w, len(missing) + 1)
		subset_encode(w, missing, self.norm.num_edges())
		delta_encode(w, len(changed) + 1)
		subset_encode(w, [i for i, _, _ in changed], slots)
		for _, value, others in changed:
			uniform_encode(w, value, others)
		return w.bits()

	def decode(self, bits: Bits | str) -> tuple[Change, ...]:
		"""The changes of a codeword, in the order of
		:func:`~itgad.changes.changes_of`."""
		r = BitReader(bits)

		def subset(n: int) -> tuple[int, ...]:
			k = delta_decode(r) - 1
			if k > n:
				raise DecodeError(f"{k} changes, but there are only {n} places")
			return subset_decode(r, n, k)

		missing = set(subset(self.norm.num_edges()))
		slots = self._slots(missing)
		out = [
			Change(ChangeKind.MISSING_VERTEX, x)
			for x, kept in enumerate(self._kept(missing))
			if not kept
		]
		out += [Change(ChangeKind.MISSING_EDGE, k) for k in missing]
		for i in subset(len(slots)):
			kind, where, label, part = slots[i]
			others = self._others(part)
			found = None
			if others is not None:
				if others == 0:
					raise DecodeError("a label changed, but there is no other")
				found = uniform_decode(r, others)
				found += found >= label
			out.append(Change(kind, where, label, found))
		if not r.at_end():
			raise DecodeError(f"{r.remaining} bits are left over")
		on_vertices = (ChangeKind.VERTEX_LABEL, ChangeKind.MISSING_VERTEX)
		return tuple(
			sorted(out, key=lambda c: (c.kind not in on_vertices, c.where, c.label))
		)


class ExtraCode:
	"""The code for an extra edge at one norm, in data of one type with these
	alphabets."""

	def __init__(
		self, norm: Graph, graph_type: GraphType, alphabets: Alphabets
	) -> None:
		self.norm, self.graph_type, self.alphabets = norm, graph_type, alphabets
		self.roles = 3 if graph_type.loops else 2
		self.mixed = graph_type.directedness is Directedness.MIXED

	def _labels(self, a: Attachment) -> list[tuple[Part, tuple[int, ...]]]:
		"""The label sets that are sent, each with its part."""
		edge = Part.DIRECTED if a.directed else Part.UNDIRECTED
		sets = [(edge, a.labels), *((Part.VERTEX, labels) for _, labels in a.outside)]
		return [
			(part, labels)
			for part, labels in sets
			if self.graph_type.labeling(part) is not Labeling.NONE
		]

	def length(self, a: Attachment, theoretical: bool = False) -> int | float:
		"""The length of the codeword of an extra edge, in bits."""
		inside, outside = len(a.inside), len(a.outside)
		bits = (
			2
			+ self.mixed
			+ delta_length(inside)
			+ subset_length(self.norm.num_vertices, inside, theoretical)
			+ delta_length(outside + 1)
		)
		if a.directed:
			bits += (inside + outside) * uniform_length(self.roles, theoretical)
		for part, labels in self._labels(a):
			size = self.alphabets.size(part)
			if self.graph_type.labeling(part) is Labeling.SINGLE:
				bits += uniform_length(size, theoretical)
			else:
				bits += delta_length(len(labels))
				bits += subset_length(size, len(labels), theoretical)
		return bits

	def encode(self, a: Attachment) -> Bits:
		"""The codeword of an extra edge."""
		w = BitWriter()
		w.write(0b11, 2)
		if self.mixed:
			w.write_bit(a.directed)
		delta_encode(w, len(a.inside))
		subset_encode(w, [x for x, _ in a.inside], self.norm.num_vertices)
		delta_encode(w, len(a.outside) + 1)
		if a.directed:
			roles = [role for _, role in a.inside] + [role for role, _ in a.outside]
			for role in roles:
				uniform_encode(w, role - TAIL, self.roles)
		for part, labels in self._labels(a):
			size = self.alphabets.size(part)
			if self.graph_type.labeling(part) is Labeling.SINGLE:
				uniform_encode(w, labels[0], size)
			else:
				delta_encode(w, len(labels))
				subset_encode(w, labels, size)
		return w.bits()

	def decode(self, bits: Bits | str) -> Attachment:
		"""The extra edge of a codeword."""
		r = BitReader(bits)
		t = self.graph_type
		if r.read(2) != 0b11:
			raise DecodeError("this is not the codeword of an extra edge")
		if self.mixed:
			directed = r.read_bit() == 1
		else:
			directed = t.directedness is Directedness.DIRECTED

		def subset(n: int) -> tuple[int, ...]:
			k = delta_decode(r)
			if k > n:
				raise DecodeError(f"a set of {k}, but there are only {n}")
			return subset_decode(r, n, k)

		def label_set(part: Part) -> tuple[int, ...]:
			labeling, size = t.labeling(part), self.alphabets.size(part)
			if labeling is Labeling.NONE:
				return ()
			if labeling is Labeling.SINGLE:
				return (uniform_decode(r, size),)
			return subset(size)

		xs = subset(self.norm.num_vertices)
		new = delta_decode(r) - 1
		roles = [
			TAIL + uniform_decode(r, self.roles) if directed else MEMBER
			for _ in range(len(xs) + new)
		]
		labels = label_set(Part.DIRECTED if directed else Part.UNDIRECTED)
		outside = [(role, label_set(Part.VERTEX)) for role in roles[len(xs) :]]
		if not r.at_end():
			raise DecodeError(f"{r.remaining} bits are left over")
		inside = tuple(zip(xs, roles, strict=False))
		return Attachment(directed, inside, tuple(outside), labels)

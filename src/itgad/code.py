"""A code for the changes that turn the norm into a near match.

This is an addition to GBAD, which counts changes instead. Sender and receiver know the
norm and the data's type and alphabets. The codeword has:

1. the number of missing edges, plus 1, in Elias delta, and which edges they are, as a
   subset of the norm's edges;
2. the number of changed labels, plus 1, in Elias delta, and which labels they are, as a
   subset of the labels on what is left of the norm (its vertices first, then its
   edges, each with its labels in order);
3. for each changed label in a single-labeled part, which of the other labels of the
   alphabet is there instead, in a fixed-length code. In a multi-labeled part a label
   can only be missing, so nothing is sent.

The missing vertices are those that have lost every edge, so they are not sent.
"""

from __future__ import annotations

from collections.abc import Sequence

from itgad.changes import Change, ChangeKind
from itgad.errors import AnomalyError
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
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType, Labeling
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

"""Places to extend a pattern at, and the automorphisms that make them equivalent.

A *place* on a pattern describes one new edge: its kind (directedness and
labels), the pattern vertices at its ends, and the new vertices it brings in. In
multi-labeled data it can also describe one more label for a vertex or an edge.
Two places are *equivalent* when an automorphism of the pattern turns one into
the other, and the places equivalent to one are its *orbit*. Extending an
instance list keeps it complete only if a whole orbit is extended together: the
instances are stored with one embedding each, so the same extension can show up
at different, equivalent places.

A pattern can have a factorial number of automorphisms (a star with 10 equal
leaves has 3,628,800), so they are never listed. A few of them that generate the
rest are enough to walk through an orbit, and :func:`reduced` keeps at most
``n (n - 1) / 2`` of them for a pattern with ``n`` vertices. They come from one of
two sources, which give the same group:

* :func:`canonical_generators`: the canonical-form search, which finds them as it
  works;
* :func:`lookup_generators`: the instance lists, without any search. When an edge
  is added at place ``d``, an automorphism of the new pattern either fixes the new
  edge, and so comes from an automorphism of the old pattern that fixes ``d``
  (:func:`stabilizer`), or moves it to another edge. For each edge it can move to,
  one automorphism is enough, and looking up one instance without that edge finds
  it. The same holds for an added label.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from itertools import pairwise
from typing import TypeVar

from itgm.codes.canonical import automorphism_generators
from itgm.graphs.edges import Edge, UndirectedEdge
from itgm.graphs.graph import Graph

AUTOMORPHISMS = ("canonical", "lookup")
"""The sources of automorphisms."""

Permutation = tuple[int, ...]
"""``a[x]`` is where vertex ``x`` goes."""

EDGE_LABEL, VERTEX_LABEL = -1, -2
"""The kinds of the places that add a label."""

# What a vertex is to an edge.
MEMBER, TAIL, HEAD, BOTH = 0, 1, 2, 3

Ends = tuple[tuple[int, int], ...]
"""An edge's ``(vertex, role)`` pairs, sorted."""

Place = tuple[int, Ends, tuple]
"""``(kind, inside, outside)``.

For a new edge: its kind, a number from 0 that stands for its directedness and
labels; its ends in the pattern; and the sorted ``(role, label number)`` pairs of the
new vertices. For a new label on a vertex: ``VERTEX_LABEL``, the vertex as the only
end, and ``(label,)``. For one on an edge: ``EDGE_LABEL``, the edge's ends, and
``(directed, the edge's labels, label)``, which parallel edges with the same labels
share. An automorphism moves only ``inside``."""

T = TypeVar("T", bound=Hashable)


def edge_ends(edge: Edge) -> Ends:
	"""The vertices of ``edge`` with their roles."""
	if isinstance(edge, UndirectedEdge):
		return tuple((v, MEMBER) for v in sorted(edge.vertices))
	return tuple(
		(v, (BOTH if v in edge.tail else HEAD) if v in edge.head else TAIL)
		for v in sorted(edge.all_vertices())
	)


def move_ends(ends: Ends, a: Sequence[int]) -> Ends:
	"""``ends`` with each vertex ``x`` replaced by ``a[x]``."""
	return tuple(sorted([(a[x], role) for x, role in ends]))


def move_place(place: Place, a: Sequence[int]) -> Place:
	"""The place that automorphism ``a`` turns ``place`` into."""
	return (place[0], move_ends(place[1], a), place[2])


# -- permutations -----------------------------------------------------------------


def compose(a: Sequence[int], b: Sequence[int]) -> Permutation:
	"""First ``b``, then ``a``."""
	return tuple([a[x] for x in b])


def inverse(a: Sequence[int]) -> Permutation:
	out = [0] * len(a)
	for x, y in enumerate(a):
		out[y] = x
	return tuple(out)


def reduced(generators: Iterable[Permutation], n: int) -> list[Permutation]:
	"""At most ``n (n - 1) / 2`` permutations of ``0 .. n-1`` that generate the same
	group as ``generators`` (Sims' filter).

	One permutation is kept for each pair of the first point moved and where it
	goes. A second one with the same pair is replaced by its product with the
	inverse of the first, which moves only later points.
	"""
	kept: dict[tuple[int, int], tuple[Permutation, Permutation]] = {}
	for a in generators:
		while True:
			x = next((x for x in range(n) if a[x] != x), None)
			if x is None:
				break
			if (x, a[x]) not in kept:
				kept[x, a[x]] = (a, inverse(a))
				break
			a = compose(kept[x, a[x]][1], a)
	return [kept[key][0] for key in sorted(kept)]


def orbit(
	item: T,
	generators: Sequence[Permutation],
	n: int,
	move: Callable[[T, Permutation], T],
) -> dict[T, Permutation]:
	"""Everything that the group turns ``item`` into, each with one member of the
	group that does it. ``item`` comes first, with the identity."""
	found = {item: tuple(range(n))}
	queue = [item]
	for x in queue:
		for a in generators:
			y = move(x, a)
			if y not in found:
				found[y] = compose(a, found[x])
				queue.append(y)
	return found


def stabilizer(
	reached: Mapping[T, Permutation],
	generators: Sequence[Permutation],
	n: int,
	move: Callable[[T, Permutation], T],
) -> list[Permutation]:
	"""Generators of the members of the group that fix an item, given its
	:func:`orbit` (Schreier's lemma)."""
	back = {y: inverse(b) for y, b in reached.items()}
	return reduced(
		(
			compose(back[move(x, a)], compose(a, b))
			for x, b in reached.items()
			for a in generators
		),
		n,
	)


# -- automorphisms ----------------------------------------------------------------


def canonical_generators(pattern: Graph) -> list[Permutation]:
	"""Generators of ``pattern``'s automorphisms, from the canonical-form search."""
	return reduced(automorphism_generators(pattern), pattern.num_vertices)


def edge_generators(pattern: Graph) -> list[Permutation]:
	"""Generators of the automorphisms of a pattern with one edge, or none: vertices
	with the same role and label can be swapped."""
	roles = dict(edge_ends(pattern.edges[0])) if pattern.edges else {}
	alike: dict[tuple, list[int]] = {}
	for x, labels in enumerate(pattern.vertex_labels):
		alike.setdefault((roles.get(x), labels), []).append(x)
	return _swaps(alike.values(), pattern.num_vertices)


def _swaps(groups: Iterable[Sequence[int]], n: int) -> list[Permutation]:
	"""Generators of every permutation that moves points only inside a group."""
	out = []
	for group in groups:
		for x, y in pairwise(group):
			a = list(range(n))
			a[x], a[y] = y, x
			out.append(tuple(a))
	return out


def lookup_generators(
	place: Place,
	reached: Mapping[Place, Permutation],
	generators: Sequence[Permutation],
	n: int,
	embedding: Sequence[int],
	others: Iterable[tuple[Place, Sequence[int], Sequence[int]]],
) -> list[Permutation]:
	"""Generators of the automorphisms of the pattern ``Q`` made by adding an edge or a
	label at ``place`` to a pattern ``P`` with ``n`` vertices.

	``reached`` is the :func:`orbit` of ``place`` under ``generators``, those of
	``P``. The new vertices of ``Q`` are numbered from ``n`` in the order ``place``
	lists them. ``embedding`` lays ``Q`` over one of its instances, ``C``. Each of
	``others`` is an edge or label ``e`` of ``C`` for which ``C`` without ``e`` is an
	instance of ``P``: the place of ``e`` read through the stored embedding of that
	instance, the embedding itself, and the ends of ``e`` outside the instance in the
	order the place lists them. Those at places outside the orbit are ignored.
	"""
	outside = place[2] if place[0] >= 0 else ()
	size = n + len(outside)
	new = tuple(range(n, size))
	found = [(*a, *new) for a in stabilizer(reached, generators, n, move_place)]
	alike: dict[tuple[int, int], list[int]] = {}
	for x, end in zip(new, outside, strict=True):
		alike.setdefault(end, []).append(x)
	found += _swaps(alike.values(), size)
	at = {v: x for x, v in enumerate(embedding)}
	for where, vertices, ends in others:
		a = reached.get(where)
		if a is not None:
			found.append(
				tuple([at[vertices[x]] for x in a] + [at[v] for v in ends]),
			)
	return reduced(found, size)

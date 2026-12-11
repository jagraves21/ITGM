"""Datasets: one graph, or a collection of graphs, sharing label alphabets."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace
from functools import reduce

from itgm.errors import GraphError
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType
from itgm.graphs.labels import Alphabets, LabelMaps, Part


class Dataset:
	"""An immutable dataset of one graph or a list of graphs.

	Every graph must have the same :class:`~itgm.graphs.labels.Alphabets`. The dataset
	holds one optional label map per part; each must be at least as long as its
	alphabet.
	"""

	__slots__ = ("_graphs", "_is_single", "_label_maps")

	def __init__(
		self, graphs: Graph | Sequence[Graph], label_maps: LabelMaps | None = None
	) -> None:
		if isinstance(graphs, Graph):
			self._graphs: tuple[Graph, ...] = (graphs,)
			self._is_single = True
		else:
			self._graphs = tuple(graphs)
			self._is_single = False
		if not self._graphs:
			raise GraphError("a dataset needs at least one graph")
		for i, g in enumerate(self._graphs):
			if not isinstance(g, Graph):
				raise GraphError(f"item {i} of the dataset is not a Graph: {g!r}")
		alphabets = self._graphs[0].alphabets
		for i, g in enumerate(self._graphs):
			if g.alphabets != alphabets:
				raise GraphError(
					f"graph {i} has alphabets {g.alphabets}, "
					f"but graph 0 has {alphabets}"
				)

		if label_maps is None:
			label_maps = LabelMaps()
		elif not isinstance(label_maps, LabelMaps):
			raise GraphError(f"label_maps must be a LabelMaps, got {label_maps!r}")
		for part in Part:
			m = label_maps.get(part)
			if m is not None and len(m) < alphabets.size(part):
				raise GraphError(
					f"the {part.value} label map has {len(m)} names, but the "
					f"alphabet has {alphabets.size(part)} labels"
				)
		self._label_maps = label_maps

	@property
	def graphs(self) -> tuple[Graph, ...]:
		return self._graphs

	@property
	def is_single(self) -> bool:
		"""True when the dataset was built from one :class:`Graph`."""
		return self._is_single

	@property
	def alphabets(self) -> Alphabets:
		"""The alphabets shared by every graph."""
		return self._graphs[0].alphabets

	@property
	def label_maps(self) -> LabelMaps:
		return self._label_maps

	def __len__(self) -> int:
		return len(self._graphs)

	def __iter__(self) -> Iterator[Graph]:
		return iter(self._graphs)

	def __getitem__(self, i: int) -> Graph:
		return self._graphs[i]

	def minimal_type(self) -> GraphType:
		"""The smallest type that every graph can be viewed as.

		Graphs with no edges fit any directedness, so they do not affect it.
		"""
		types = [g.minimal_type() for g in self._graphs]
		with_edges = [t for g, t in zip(self._graphs, types, strict=True) if g.edges]
		directedness = reduce(
			lambda a, b: a | b,
			(t.directedness for t in with_edges),
			with_edges[0].directedness if with_edges else Directedness.UNDIRECTED,
		)
		types = [replace(t, directedness=directedness) for t in types]
		return reduce(lambda a, b: a | b, types)

	def validate(self, t: GraphType) -> None:
		"""Raise :class:`~itgm.errors.GraphTypeError` if any graph breaks ``t``."""
		for i, g in enumerate(self._graphs):
			try:
				g.validate(t)
			except GraphError as exc:
				raise type(exc)(f"graph {i}: {exc}") from None

	def __eq__(self, other: object) -> bool:
		if not isinstance(other, Dataset):
			return NotImplemented
		return (
			self._is_single == other._is_single
			and self._graphs == other._graphs
			and self._label_maps == other._label_maps
		)

	def __hash__(self) -> int:
		return hash((self._is_single, self._graphs, self._label_maps))

	def __repr__(self) -> str:
		if self._is_single:
			return f"Dataset({self._graphs[0]!r})"
		return f"Dataset({len(self._graphs)} graphs)"

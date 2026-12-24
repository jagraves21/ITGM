"""What a search returns."""

from __future__ import annotations

from dataclasses import dataclass

from itgm.compression import Instance
from itgm.graphs.graph import Graph


@dataclass(frozen=True)
class MinedPattern:
	"""A pattern that compresses the data."""

	graph: Graph
	size: int
	"""Its number of edges."""
	mdl: int | float
	""":math:`L(H) + L(D \\mid H)`, in bits."""
	bits_saved: int | float
	""":math:`L(D)` minus ``mdl``."""
	num_instances: int
	"""How many instances it has in the data, overlapping ones included."""
	instances: tuple[Instance, ...]
	"""The disjoint instances that ``mdl`` compresses the data by."""
	optimal: bool
	"""Whether ``instances`` are proven to be a best choice."""


@dataclass(frozen=True)
class MiningResult:
	"""The result of :func:`~itgm.mining.miner.mine`."""

	patterns: tuple[MinedPattern, ...]
	"""The best patterns, best first. Only patterns that save bits are listed."""
	uncompressed: int | float
	""":math:`L(D)`, in bits."""
	largest_size: int
	"""The largest pattern size that was searched, in edges."""
	complete: bool
	"""Whether every pattern that ``max_size`` and ``min_instances`` allow was
	searched. ``False`` when the search stopped by itself because the next size
	could have had too many instances."""

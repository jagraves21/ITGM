"""ITGM: Information-Theoretic Graph Mining.

The attribute :data:`backend` reports which implementation is active:
``"cpp"`` for the compiled extension or ``"python"`` for the pure-Python
fallback. See :mod:`itgm._backend` for how it is chosen.
"""

from itgm import _backend
from itgm._version import __version__
from itgm.errors import FormatError, GraphError, GraphTypeError
from itgm.graphs import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Directedness,
	Edge,
	Graph,
	GraphBuilder,
	GraphType,
	Labeling,
	LabelMap,
	LabelMaps,
	Part,
	UndirectedEdge,
)

backend, _impl = _backend.select()
_backend.activate(_impl)

__all__ = [
	"Alphabets",
	"Dataset",
	"DirectedEdge",
	"Directedness",
	"Edge",
	"FormatError",
	"Graph",
	"GraphBuilder",
	"GraphError",
	"GraphType",
	"GraphTypeError",
	"LabelMap",
	"LabelMaps",
	"Labeling",
	"Part",
	"UndirectedEdge",
	"__version__",
	"backend",
]

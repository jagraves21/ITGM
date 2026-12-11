"""ITGM: Information-Theoretic Graph Mining.

The attribute :data:`backend` reports which implementation is active:
``"cpp"`` for the compiled extension or ``"python"`` for the pure-Python
fallback. See :mod:`itgm._backend` for how it is chosen.
"""

from itgm import _backend
from itgm._version import __version__
from itgm.dataset import Dataset
from itgm.errors import GraphError, GraphTypeError
from itgm.graph import DirectedEdge, Edge, Graph, GraphBuilder, UndirectedEdge
from itgm.graph_type import Directedness, GraphType, Labeling
from itgm.labels import Alphabets, LabelMap, LabelMaps, Part

backend, _impl = _backend.select()

__all__ = [
	"Alphabets",
	"Dataset",
	"DirectedEdge",
	"Directedness",
	"Edge",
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

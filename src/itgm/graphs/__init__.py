"""Graph data structures: the general graph, its types, labels and datasets.

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.edges`          ``UndirectedEdge``, ``DirectedEdge``
:mod:`.graph`          ``Graph`` (immutable, hashable)
:mod:`.builder`        ``GraphBuilder`` (mutable workspace)
:mod:`.graph_type`     ``GraphType``, ``Directedness``, ``Labeling``
:mod:`.labels`         ``Alphabets``, ``LabelMap``, ``LabelMaps``, ``Part``
:mod:`.dataset`        ``Dataset``, ``match_labels``
=====================  ====================================================
"""

from itgm.graphs.builder import GraphBuilder
from itgm.graphs.dataset import Dataset, match_labels
from itgm.graphs.edges import DirectedEdge, Edge, UndirectedEdge
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Alphabets, LabelMap, LabelMaps, Part

__all__ = [
	"Alphabets",
	"Dataset",
	"DirectedEdge",
	"Directedness",
	"Edge",
	"Graph",
	"GraphBuilder",
	"GraphType",
	"LabelMap",
	"LabelMaps",
	"Labeling",
	"Part",
	"UndirectedEdge",
	"match_labels",
]

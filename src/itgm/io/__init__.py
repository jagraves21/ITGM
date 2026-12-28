"""Reading and writing graphs: native file formats and converters.

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.native`         ``.itgm`` graph files: ``read_dataset``, ``write_dataset``
:mod:`.label_maps`     ``.labels`` files: ``read_label_maps``, ``write_label_maps``
:mod:`.instances`      ``.instances`` files: ``read_instances``,
                       ``write_instances``, and for a collection of graphs
                       ``read_collection_instances``,
                       ``write_collection_instances``
:mod:`.networkx`       ``from_networkx``, ``to_networkx`` (needs networkx)
:mod:`.subdue`         SUBDUE ``.g`` files: ``read_subdue``, ``write_subdue``
:mod:`.gspan`          gSpan transactions: ``read_gspan``, ``write_gspan``
:mod:`.edgelist`       edge lists: ``read_edgelist``, ``write_edgelist``
:mod:`.tudataset`      TU Dortmund datasets: ``read_tudataset``
=====================  ====================================================

Readers take a path or an open text file; writers take a path or a writable
text file. Malformed input raises :class:`~itgm.errors.FormatError`.
"""

from itgm.io.edgelist import read_edgelist, write_edgelist
from itgm.io.gspan import read_gspan, write_gspan
from itgm.io.instances import (
	read_collection_instances,
	read_instances,
	write_collection_instances,
	write_instances,
)
from itgm.io.label_maps import read_label_maps, write_label_maps
from itgm.io.native import read_dataset, read_graph, write_dataset, write_graph
from itgm.io.networkx import from_networkx, to_networkx
from itgm.io.subdue import read_subdue, write_subdue
from itgm.io.tudataset import read_tudataset

__all__ = [
	"from_networkx",
	"read_collection_instances",
	"read_dataset",
	"read_edgelist",
	"read_graph",
	"read_gspan",
	"read_instances",
	"read_label_maps",
	"read_subdue",
	"read_tudataset",
	"to_networkx",
	"write_collection_instances",
	"write_dataset",
	"write_edgelist",
	"write_graph",
	"write_gspan",
	"write_instances",
	"write_label_maps",
	"write_subdue",
]

"""Compressing a graph by disjoint instances of a pattern, and L(D | H).

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.instances`      ``Instance``, ``check_instances``, ``check_pattern``
:mod:`.scheme`         ``Mode`` (collapsing, non-collapsing, lossless) and
                       ``Scheme``, the labels and type of a compressed graph
:mod:`.compress`       ``compress`` and its result, ``Compressed``
:mod:`.decompress`     ``decompress`` (lossless mode)
:mod:`.length`         ``compressed_stats``, ``compressed_length`` (L(D | H)),
                       ``mdl_score`` and ``Score``
=====================  ====================================================

See docs/theory/compression.md for the three modes.
"""

from itgm.compression.compress import Compressed, compress
from itgm.compression.decompress import decompress
from itgm.compression.instances import Instance, check_instances, check_pattern
from itgm.compression.length import (
	Score,
	compressed_length,
	compressed_stats,
	mdl_score,
)
from itgm.compression.scheme import Mode, Scheme

__all__ = [
	"Compressed",
	"Instance",
	"Mode",
	"Scheme",
	"Score",
	"check_instances",
	"check_pattern",
	"compress",
	"compressed_length",
	"compressed_stats",
	"decompress",
	"mdl_score",
]

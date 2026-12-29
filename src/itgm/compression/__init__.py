"""Compressing a graph by disjoint instances of a pattern, and L(D | H).

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.instances`      ``Instance``, ``check_instances``, ``check_pattern``
:mod:`.scheme`         ``Mode`` (collapsing, non-collapsing, lossless,
                       lossless-ports) and
                       ``Scheme``, the alphabets and type of a compressed graph
:mod:`.header`         the content type: which features the data really uses
:mod:`.attachments`    ``Attachments``: where edges attached inside instances
:mod:`.ports`          the same, as port labels (lossless-ports mode)
:mod:`.compress`       ``compress`` and its result, ``Compressed``
:mod:`.decompress`     ``decompress`` (lossless modes)
:mod:`.codeword`       ``encode_compressed``, ``decode_compressed``
:mod:`.length`         ``compressed_stats``, ``compressed_length`` (L(D | H)),
                       ``mdl_score`` and ``Score``
:mod:`.find`           ``find_instances``: every instance of a pattern;
                       ``complete_instance``
:mod:`.names`          ``compressed_label_maps``: names for the new labels
:mod:`.select`         ``select_instances``: which disjoint instances to use;
                       ``Selection``, ``Method`` and ``Objective``
:mod:`.collection`     the same for a collection of graphs, of which only some
                       are compressed; ``CollectionSelection``
:mod:`.candidates`     fast lengths for sets of instances
:mod:`.exact`          the exact searches
=====================  ====================================================

See docs/theory/compression.md for the modes and for choosing the instances.
"""

from itgm.compression.attachments import Attachments
from itgm.compression.codeword import decode_compressed, encode_compressed
from itgm.compression.collection import (
	CollectionSelection,
	collection_length,
	collection_score,
	decode_collection,
	encode_collection,
	find_in_collection,
	list_length,
	select_in_collection,
)
from itgm.compression.compress import Compressed, compress
from itgm.compression.decompress import decompress
from itgm.compression.find import complete_instance, find_instances
from itgm.compression.instances import Instance, check_instances, check_pattern
from itgm.compression.length import (
	Score,
	compressed_length,
	compressed_stats,
	mdl_score,
)
from itgm.compression.names import compressed_label_maps
from itgm.compression.scheme import Mode, Scheme
from itgm.compression.select import (
	Method,
	Objective,
	Selection,
	select_instances,
)

__all__ = [
	"Attachments",
	"CollectionSelection",
	"Compressed",
	"Instance",
	"Method",
	"Mode",
	"Objective",
	"Scheme",
	"Score",
	"Selection",
	"check_instances",
	"check_pattern",
	"collection_length",
	"collection_score",
	"complete_instance",
	"compress",
	"compressed_label_maps",
	"compressed_length",
	"compressed_stats",
	"decode_collection",
	"decode_compressed",
	"decompress",
	"encode_collection",
	"encode_compressed",
	"find_in_collection",
	"list_length",
	"find_instances",
	"mdl_score",
	"select_in_collection",
	"select_instances",
]

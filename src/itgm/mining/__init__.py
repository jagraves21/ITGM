"""Finding the patterns that compress a graph best.

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.miner`          ``mine`` and ``Miner``, the search one size at a time
:mod:`.result`         ``MiningResult`` and ``MinedPattern``
:mod:`.scoring`        choosing the instances that score a pattern, and the
                       minimum number of disjoint instances
:mod:`.extend`         extending a pattern by an edge, with its instances
:mod:`.places`         extension places, orbits and automorphisms
:mod:`.duplicates`     recognizing a pattern that was reached before
:mod:`.store`          instance lists, and where they are kept
=====================  ====================================================
"""

from itgm.mining.miner import MAX_INSTANCES, Miner, mine
from itgm.mining.result import MinedPattern, MiningResult

__all__ = [
	"MAX_INSTANCES",
	"MinedPattern",
	"Miner",
	"MiningResult",
	"mine",
]

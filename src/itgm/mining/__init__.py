"""Finding the patterns that compress a graph best.

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.miner`          ``mine``, ``resume`` and ``Miner``, the search one size at
                       a time
:mod:`.search`         finding and scoring the patterns of one size, in Python
:mod:`.ordered`        searches that extend one pattern at a time, in Python
:mod:`.bound`          leaving out patterns that cannot lead to one of the best
:mod:`.initial`        the patterns that a search starts from, if you give any
:mod:`.waiting`        which pattern those take next
:mod:`.hooks`          your own functions to rank, filter and watch: ``Candidate``,
                       ``Verdict`` and ``Status``
:mod:`.result`         ``MiningResult``, ``MinedPattern`` and ``ExtensionGraph``
:mod:`.scoring`        choosing the instances that score a pattern, and the
                       minimum number of disjoint instances
:mod:`.extend`         extending a pattern by an edge, with its instances
:mod:`.places`         extension places, orbits and automorphisms
:mod:`.duplicates`     recognizing a pattern that was reached before
:mod:`.store`          instance lists, and keeping them in memory
:mod:`.disk`           searching with a results folder, which can be resumed
:mod:`.spilling`       the same for searches that extend one pattern at a time
:mod:`.state`          what those need to go on later
:mod:`.saved`          results folders: writing, reading, combining, checking
:mod:`.binary`         the ``.bin`` files in them
:mod:`.settings`       the settings of a search
=====================  ====================================================
"""

from itgm.mining.hooks import Candidate, Status, Verdict
from itgm.mining.miner import MAX_INSTANCES, Miner, mine, resume
from itgm.mining.result import ExtensionGraph, MinedPattern, MiningResult, SizeCount
from itgm.mining.saved import Run, check_run, combine_run, open_run
from itgm.mining.settings import Settings

__all__ = [
	"MAX_INSTANCES",
	"Candidate",
	"ExtensionGraph",
	"MinedPattern",
	"Miner",
	"MiningResult",
	"Run",
	"Settings",
	"SizeCount",
	"Status",
	"Verdict",
	"check_run",
	"combine_run",
	"mine",
	"open_run",
	"resume",
]

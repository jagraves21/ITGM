"""ITGAD, Information-Theoretic Graph Anomaly Detection: where a graph almost follows
its best pattern.

The method is GBAD, graph-based anomaly detection, by William Eberle and Lawrence
Holder:

* W. Eberle and L. Holder. Anomaly detection in data represented as graphs.
  *Intelligent Data Analysis* 11(6), 2007.
* W. Eberle, L. Holder and D. Cook. Identifying threats using graph-based anomaly
  detection. In *Machine Learning in Cyber Trust*, Springer, 2009.

This is an independent implementation, not their software, which is called ``gbad``.
What it adds to the method is marked as an addition where it is described: costs that
can be set for each kind of change, the score in bits (:class:`.ChangeCode`), and
graphs of every type that :mod:`itgm` has.

It takes two steps. :mod:`itgm.mining` finds the pattern that compresses the data best,
the **norm**, and :func:`find_anomalies` finds the places that differ from it a little::

    from itgm.mining import mine
    import itgad

    result = mine(data)
    found = itgad.find_anomalies(data, result.patterns[0])

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.anomalies`      ``find_anomalies`` and its result, ``Findings``
:mod:`.changes`        ``Change``, ``ChangeKind`` and ``Costs``
:mod:`.code`           ``ChangeCode``: a code for changes, for the score in bits
:mod:`.near`           finding the near matches of a pattern
:mod:`.errors`         ``AnomalyError``
=====================  ====================================================

See docs/theory/anomalies.md for the definitions.
"""

from itgad.anomalies import Anomaly, Findings, Score, find_anomalies
from itgad.changes import Change, ChangeKind, Costs
from itgad.code import ChangeCode
from itgad.errors import AnomalyError

__all__ = [
	"Anomaly",
	"AnomalyError",
	"Change",
	"ChangeCode",
	"ChangeKind",
	"Costs",
	"Findings",
	"Score",
	"find_anomalies",
]

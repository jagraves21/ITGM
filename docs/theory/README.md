# Theory

These pages explain what ITGM computes. Each one builds on the ones before it, from what
a graph is to how the best patterns in it are found. [The guide](../guide/) shows how to
use all of it.

[**Graph Types**](graph-types.md) defines the graphs that ITGM works with, from simple
graphs to mixed hypergraphs with loops, parallel edges and several labels on each vertex
and edge. The other pages use its terms and notation, and the example graphs at its end.

[**How Graphs Are Encoded**](encoding.md) turns any of those graphs into a string of
bits that can be decoded again. It starts with codes for integers and subsets, builds
the code for a whole graph from them, and works through an example by hand. The length
of that string is how ITGM measures a graph.

[**Graph Compression**](compression.md) uses those lengths to measure a pattern: how
many bits does it take to send the pattern, and then the graph with the pattern's
instances replaced? It defines the ways to replace them, shows where the lossy ones
mislead, and explains how to choose among instances that overlap. It ends with
collections of graphs, of which only some are compressed. The experiments it
cites are in [`compression-experiments.py`](compression-experiments.py), with their
output in [`compression-experiments.txt`](compression-experiments.txt).

[**Mining**](mining.md) looks for the pattern with the best such score. It shows how to
build every pattern in a graph without missing any, how to recognize one that was built
before, and how to search when there are too many to try them all. It also has the
proofs, and measurements of the different methods.

[**Anomalies**](anomalies.md) looks for the places that almost have the best pattern, and for
extra parts at those that do. It
defines what may differ and how the places are ranked. The method is GBAD, by William
Eberle and Lawrence Holder, and the page says what `itgad` adds to it.

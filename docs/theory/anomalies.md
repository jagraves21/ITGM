# Anomalies

A pattern that compresses a graph well says what is normal in it. A place that almost
has the pattern, but not quite, may be an anomaly: a transaction with one step missing,
or a machine that talks to the wrong server. This page defines the anomalies that
`itgad` finds.

The method is **GBAD** (Graph-Based Anomaly Detection), by William Eberle and Lawrence
Holder; see [Prior Work](#prior-work). `itgad` (Information-Theoretic Graph Anomaly
Detection) is a separate program that follows their method on top of ITGM. It is not
their software, which is called `gbad`. What it adds is marked as an **addition** below.

## Two Steps

1. **Find the norm.** ITGM [mines](mining.md) the data graph $D$ for the pattern $H$ with
   the smallest $L(H) + L(D \mid H)$. The **norm** is this pattern, or any other
   connected graph with at least one edge that you want to compare the data with.
2. **Find what differs from it.** `itgad` looks for the places in $D$ that differ from
   $H$ in a few ways, and ranks them.

GBAD's idea is that someone who hides something imitates what is normal, so a small
difference from the norm is more suspicious than a large one. It is also more suspicious
if it is rare.

GBAD looks for three kinds of anomalies: labels that changed, parts that are missing, and
parts that are extra. This page covers the first two.

## Near Matches

A **near match** of $H$ lays a part of $H$ over $D$:

- Some edges of $H$ may be missing. A vertex that has lost all of its edges is missing
  too. What is left must have an edge and be connected.
- Each vertex that is left lies on a different data vertex, and each edge that is left
  on a different data edge. An edge must be of the same kind as its data edge
  (undirected or directed), and its vertices must lie on exactly the vertices of that
  data edge, with the same direction.
- Labels may differ.

The **changes** of a near match are

| Change | Counted |
| --- | --- |
| `vertex-label`, `edge-label` | once for each label that is another one in $D$ |
| `missing-edge` | once for each missing edge |
| `missing-vertex` | once for each missing vertex |

In multi-labeled data, a near match only needs the labels of $H$ to be there, as an
[instance](compression.md#instances) does. A change is then a label of $H$ that is
missing, and more labels in $D$ are not a change.

A near match without changes is an instance of $H$. The search allows at most
`max_changes` changed labels and missing edges together, 1 by default. Missing vertices
do not count here, since they follow from the missing edges.

### Near Matches Beside Instances

By default, a near match may not share a vertex with an instance of $H$. Otherwise, the
instances themselves give many near matches: take away one vertex of an instance, and
any neighbor that sits in the right place, but has a wrong label, completes a near
match. These are an accident of what surrounds the instance, and there can be many more
of them than of real anomalies. The option `overlap` keeps them.

### One Near Match for Each Place

A **place** is a set of data vertices. Several near matches can have the same place. For
example, if a triangle's edge is missing, a symmetric norm can be laid over what is left
in several ways. Only one is kept, the first by

1. the number of changes, missing vertices included,
2. the number of missing edges, so that a wrong label comes before a missing edge,
3. the kinds of its changes, and then the canonical form of what is there, so that the
   result does not depend on how the data's vertices are numbered.

Near matches that are equal in all of these have the same score, and the first by data
vertices is kept.

One place can also lie within another. If the norm is a path $a - b - c$ and the data has
$a - b - x$, then $x$ is a wrong label, and $a - b$ alone is a near match with a missing
vertex and edge. Only the explanation with the fewest changes is of interest. The places
are therefore gone through from the fewest changes to the most, and from large to small
where they have as many. A place is dropped if it contains, or is contained in, one that
was kept before.

## Scores

The **frequency** $f$ of an anomaly is the number of places found that look the same: what
is there of the norm, with the labels that are there, is isomorphic. An anomaly with a
frequency of 1 is the only one of its kind.

### Cost

GBAD's score is

$$\text{score} = \text{cost} \times f,$$

where the cost is the number of changes. The lowest score is the most anomalous.

**Addition:** each kind of change can have a cost of its own, a number above 0, and the
cost of an anomaly is the sum over its changes. The defaults are all 1, which is GBAD's
count. Since the lowest score comes first, a lower cost moves a kind of change *up* the
list. The costs only change the scores. They do not change which places are found, or
which near match is kept for a place.

### Bits

**Addition:** the score can also be the number of bits that it takes to describe the
changes, times $f$. A receiver who knows the norm, and the type and alphabets of the
data, can then work out what is there. The norm has $q$ edges, and the codeword of a near
match with $d$ missing edges and $c$ changed labels has

1. $d + 1$ in Elias $\delta$, and [which subset](encoding.md#subset-code) of the $q$ edges is missing;
2. $c + 1$ in Elias $\delta$, and which subset of the $s$ labels on what is left of the
   norm has changed;
3. for each changed label, which of the $a - 1$ other labels of its alphabet is there
   instead, in a fixed-length code. In a multi-labeled part, the label is only missing,
   and nothing is sent.

Missing vertices are not sent, since the receiver sees which vertices have lost all of
their edges. The theoretical length is

$$|\delta(d + 1)| + \lg \binom{q}{d} + |\delta(c + 1)| + \lg \binom{s}{c}
+ \sum_{i=1}^{c} \lg (a_i - 1),$$

and rounding up each logarithm gives the length of the codeword, which is the default.

With this score, a change is worth more bits the more choices there were for it. Where
costs treat all changes alike unless you say otherwise, bits weigh them by the norm and
the alphabets.

### Example

The norm is a triangle whose vertices are labeled 0, 1 and 2 and whose edges are all
labeled 0. The data has four vertex labels and two edge labels.

- **A missing edge.** $d = 1$ and $c = 0$. The codeword has $|\delta(2)| = 4$ bits,
  $\lceil \lg 3 \rceil = 2$ for which edge, and $|\delta(1)| = 1$: 7 bits. The cost is 1.
- **A vertex labeled 3 instead of 1.** $d = 0$ and $c = 1$. The codeword has 1 bit, 4
  bits, $\lceil \lg 6 \rceil = 3$ for which of the 6 labels, and
  $\lceil \lg 3 \rceil = 2$ for the label that is there: 10 bits. The cost is 1.

If the data has each of these once, both have a cost score of 1, and bits rank the missing
edge first. With a cost of 0.5 for `vertex-label`, the wrong label comes first.

## The Search

The search takes away every set of at most `max_changes` edges that leaves $H$ connected,
skipping sets that leave a graph isomorphic to one it has seen. It lays each of these
graphs over the data one vertex at a time, always next to those already laid, and
turns back as soon as more labels differ than are still allowed. For symmetric graphs it
uses the same [conditions](compression.md#finding-each-instance-once) as the search for instances, so that each way
to choose the data vertices and edges is tried once.

The number of near matches grows quickly with `max_changes`, because a small part of
almost any norm occurs in many places. The search stops with an error at a million, unless
another limit is set.

## Prior Work

The two steps, the three kinds of anomalies, and the score of cost times frequency are
from

- W. Eberle and L. Holder,
  [Anomaly Detection in Data Represented as Graphs](https://eecs.wsu.edu/~holder/pubs/EberleIDA07.pdf),
  *Intelligent Data Analysis* 11(6), 2007;
- W. Eberle, L. Holder and D. Cook,
  [Identifying Threats Using Graph-Based Anomaly Detection](https://eecs.wsu.edu/~holder/pubs/p13-Eberle-MLCT-2009.pdf),
  in *Machine Learning in Cyber Trust*, Springer, 2009.

They have an algorithm for each kind of anomaly: GBAD-MDL for changed labels, GBAD-MPS for
missing parts and GBAD-P for extra parts. `itgad` finds the first two kinds with one
search, for graphs of [every type](graph-types.md) that ITGM has, so its results can
differ from theirs. If you use `itgad` in your work, please cite their papers for the
method.

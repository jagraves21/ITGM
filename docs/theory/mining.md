# Mining

Mining looks for the patterns $H$ that make $L(H) + L(D \mid H)$ smallest (see
[Graph Compression](compression.md)). ITGM's miner builds every pattern that occurs in
the data graph $D$, one step larger at a time, and scores each one. This page describes
the search, proves that it misses nothing, and compares five ways to recognize a
pattern that was built before. The data can also be a [collection of
graphs](#collections-of-graphs). [Finding Patterns](../guide/mining.md) shows how to use
it.

## Patterns and Instances

A **pattern** is a connected graph that has at least one [instance](compression.md#instances)
in $D$. Two isomorphic graphs are the same pattern.

Without multi-labels, an instance with edges is determined by its set of data edges. The
vertices are those that the edges touch, and the data gives their labels. A set of
vertices would not be enough: a triangle and a path of two edges can lie on the same
three vertices, but not on the same edges.

In multi-labeled data, a pattern may use only some of an element's labels. An instance
is then a pair $C = (S, \lambda)$: a set $S$ of data edges and a choice $\lambda$ of a
non-empty subset of the labels of each vertex and edge. In both cases, an instance $C$
determines a graph, written $D[C]$, and $C$ is an instance of the pattern $P$ exactly
when $D[C] \cong P$. The set of all instances of $P$ is $I(P)$. (A pattern with one
vertex and no edges has data vertices as its instances. Such patterns are scored and can
gain labels, but larger patterns grow from edges, except from a single vertex that is an
[initial pattern](#initial-patterns).)

An **embedding** of $P$ onto an instance $C$ is an isomorphism from $P$ to $D[C]$. The
miner stores one embedding $f_C$ for each instance. The others are $f_C \circ \alpha$
for the automorphisms $\alpha$ of $P$.

## Size, Steps and Places

The **size** of a pattern is its number of edges, plus its number of labels beyond the
first on each vertex and edge. A **step** makes an instance, or a pattern, larger by 1.
It adds either

- one edge that touches the instance, with one label on it and on each vertex that it
  brings in (none in an unlabeled part), or
- one more label to a vertex or an edge that has one already.

A hyperedge is added whole. $C + s$ is the instance $C$ after step $s$, and $C - s$ undoes
a step. Undoing a step must leave an instance: the last label of an element stays, an
edge can go only if it and the vertices that only it touches have at most one label
each, and what is left must be connected.

A **place** $d$ on $P$ describes a step without saying where in the data it is taken: the
new edge's kind, direction and label, and for each end either a vertex of $P$ or a new
vertex with a given label; or the vertex or edge of $P$ that gets a label, and the label.
$P \oplus d$ is the pattern after the step. Reading a step in the data through $f_C$ gives
its place on $P$.

Two places are **equivalent** if an automorphism of $P$ turns one into the other. The
places equivalent to $d$ are its **orbit**. For example, the two ends of an unlabeled
path are equivalent, so adding an edge at one end or at the other gives the same
pattern.

## Building Patterns

**Theorem 1 (a shared instance decides).** For patterns $P$ and $Q$, these are
equivalent: $P \cong Q$; $I(P) = I(Q)$; $I(P)$ and $I(Q)$ have an instance in common.

*Proof.* If $P \cong Q$, then $D[C] \cong P$ exactly when $D[C] \cong Q$, so
$I(P) = I(Q)$. A pattern has at least one instance, so equal sets share one. If $C$ is in
both, then $P \cong D[C] \cong Q$. $\blacksquare$

**Theorem 2 (one orbit gives every instance).** Let $O$ be the orbit of a place $d$ on
$P$, and let $X(O)$ be the set of all $C + s$ with $C \in I(P)$ and the place of $s$, read
through $f_C$, in $O$. Then $X(O) = I(P \oplus d)$.

*Proof.* Write $Q = P \oplus d$. If $C + s$ is in $X(O)$, the place of $s$ is $\alpha(d)$
for some automorphism $\alpha$ of $P$. Adding equivalent places gives isomorphic
patterns, so $D[C + s] \cong Q$.

Conversely, let $g$ be an embedding of $Q$ onto an instance $T$, and let $s$ be the image
of the step that $d$ adds. If that is a label, its element has another label in $P$. If it
is an edge, its new vertices touch no other edge, and it and they have at most one label
each. So $C = T - s$ is valid, and $g$ restricted to $P$ is an embedding onto it. That is
$f_C \circ \alpha$ for some automorphism $\alpha$, so the place of $s$ read through $f_C$
is $\alpha(d)$, which is in $O$. $\blacksquare$

A single place instead of its orbit can miss instances. In the path $a - b - c - d$ with
edges $0 = ab$, $1 = bc$ and $2 = cd$, let the single edges be stored as $a \to b$,
$c \to b$ and $c \to d$. Extending only at the second vertex finds only $\lbrace 0, 1
\rbrace$, and only at the first one, $\lbrace 1, 2 \rbrace$.

**Theorem 3 (every pattern is reached).** Every pattern of size at least $2$ with an edge
is $P \oplus d$ for a pattern $P$ with an edge that is one smaller.

*Proof.* If some element of an instance has two or more labels, remove one. Otherwise
there are at least two edges. Join two edges of the instance when they share a vertex.
The result is a connected graph on the edges, so one of them can be removed and leave it
connected. Remove that edge, with the vertices that only it touches. $\blacksquare$

**Theorem 4 (too few instances).** If $P \oplus d$ has $t$ instances of which no two
share a vertex, so does $P$.

*Proof.* Each instance of $P \oplus d$ contains one of $P$. $\blacksquare$

## The Search

The miner searches **breadth first**. From all patterns of size $N$, with all their
instances, it builds all patterns of size $N + 1$:

```text
for each pattern P of size N
    find every step around the instances of P, and group the places into orbits
    for each orbit O
        if the pattern that O gives is known: skip it
        collect its instances X(O)
        if fewer than min_instances of them are disjoint: drop the pattern
        score the pattern, and keep it with its instances for size N + 1
    let go of the instances of P
```

By Theorem 2, each new list of instances is complete, which the next size relies on. By
Theorems 3 and 4, every pattern with enough disjoint instances is reached through
patterns that also have enough. A place that no instance shows is never tried, so every
pattern built occurs in the data.

A pattern usually has several patterns one step smaller, so it is built more than once.
Something has to recognize it, before its instances are collected if possible.

### Beam Search

A **beam search** of width $w$ takes the loop above through the $w$ best patterns of size
$N$ only, and lets go of the instances of the others. It ranks the patterns of one size as
the final result does: by $L(H) + L(D \mid H)$, or by the user's importance, with ties
going to the smallest instance. Every pattern that is built is still scored and can be
among the results. Single edges are always all built.

By Theorem 2, the patterns that a beam search builds have complete lists of instances, so
their scores are those of the full search (with the two-stage scoring below, other
patterns may be chosen for the second stage). What is lost is Theorem 3: a pattern is
built only if some pattern one step smaller was in the beam. A good pattern can grow out
of poor ones only, so a beam search can miss the best patterns, and nothing in its result
shows by how much. If no size that was extended had more than $w$ patterns, nothing was
left out, and the result is that of the full search.

This is a table of beam searches with the default settings. *Of the best 10* counts how
many of the full search's best patterns were found:

| Graph | Largest size | Beam width | Time (s) | Patterns scored | Most bits saved | Of the best 10 |
| --- | --- | --- | --- | --- | --- | --- |
| `small-labeled` | 5 | all | 1.56 | 7,514 | 318 | 10 of 10 |
| | | 4 | 0.20 | 223 | 297 | 6 of 10 |
| | | 10 | 0.26 | 487 | 318 | 9 of 10 |
| | | 50 | 0.69 | 1,673 | 318 | 10 of 10 |
| `toy-labeled` | 13 | all | 0.61 | 1,993 | 183 | 10 of 10 |
| | | 4 | 0.02 | 126 | 150 | 0 of 10 |
| | | 10 | 0.04 | 261 | 150 | 0 of 10 |
| | | 50 | 0.14 | 842 | 183 | 10 of 10 |
| `toy-multi-labeled` | 9 | all | 0.17 | 643 | 7 | 9 of 9 |
| | | 4 | 0.00 | 31 | 0 | 0 of 9 |
| | | 10 | 0.02 | 158 | 7 | 9 of 9 |
| | | 50 | 0.10 | 473 | 7 | 9 of 9 |
| `large-multi-labeled` | 3 | all | 12.7 | 2,375 | 3,596 | 10 of 10 |
| | | 4 | 11.8 | 246 | 3,596 | 7 of 10 |
| | | 10 | 10.3 | 492 | 3,596 | 8 of 10 |
| | | 50 | 21.6 | 1,449 | 3,596 | 10 of 10 |

A width of 50, the default, lost nothing here and was 2 to 4 times faster on the first
three graphs. On `large-multi-labeled` it was slower than the full search: a few small
patterns with many instances take almost all of the time, every search scores them, and a
beam search scores [more of them twice](#scoring). The widths were
compared on small patterns, since the full search has to finish too. For larger ones,
nothing shows how much a beam misses. [The
benchmarks](../../benchmarks/README.md#beam-widths) have more widths and graphs.

### One Pattern at a Time

These searches extend one pattern at a time, of whatever size. They start with the single
vertices and edges:

```text
while some pattern is waiting
    take the next pattern P, and let go of its instances after this
    for each new pattern that one more step gives
        score it, and let it wait with its instances
```

**Best-first search** takes the best of all waiting patterns. **Depth-first search** takes
the best of those that came from the last pattern extended, or if there are none left,
from the one before it. "Best" is as in the final result, by the first score.

**Random sampling** walks from small patterns to large ones. A walk starts at a single
vertex or edge, and each step goes to a pattern that came from the one before it. When
the walk comes to a waiting pattern, that one is taken, and the walk goes on from there
once it was extended. When nothing larger is waiting, a new walk starts. A walk only goes
where it can still come to a waiting pattern, so every pattern is taken in the end.

Each step draws $m$ of the possible patterns at random, with repetition, and goes to the
best of them. With $m = 1$, all are equally likely. With $n$ possible patterns, the one of
rank $r$ is taken with probability $((n - r + 1)^m - (n - r)^m) / n^m$, so a larger $m$
favors better patterns, but any of them can still be taken. The random numbers are those of
[SplitMix64](https://doi.org/10.1145/2714064.2660195), so Python and C++ take the same
walks.

If nothing is left waiting, all three have found the patterns of the breadth-first search
with the same scores. The proof under [Filtering](#filtering) does not use the order in
which patterns are extended, only that each one is extended with its complete instance
list, and that a duplicate check knows every pattern of the same size that was built
before. So each size keeps its duplicate check until the end. The second stage of the
[scoring](#scoring) is for the best patterns of each size, which are not known before the
end. A pattern is therefore scored again as soon as it is among the best of its size so
far, and goes back to its first score if better ones push it out.

They are meant to be stopped early. This table gives each search the same time, without a
largest size. It shows the bits that the best pattern found so far saves. The numbers in
this section were measured when the second stage was for 10 patterns, not 50:

| Graph | Search | 1 s | 10 s | 60 s | Largest size |
| --- | --- | --- | --- | --- | --- |
| `small-labeled` | breadth-first | 267 | 297 (ended) | | 5 |
| | beam | 297 | 350 | 491 | 20 |
| | depth-first | 350 | 352 | 364 | 42 |
| | best-first | 350 | 352 | 352 | 37 |
| | random | 325 | 366 | 398 | 41 |
| `large-labeled` | breadth-first | 13,480 | 18,874 | | 3 |
| | beam | 13,480 | 18,874 | | 3 |
| | depth-first | 13,480 | 18,874 | | 5 |
| | best-first | 0 | 18,874 | | 3 |
| | random | 13,480 | 16,962 | 16,962 | 17 |

- On `small-labeled`, best-first and depth-first search find a good pattern at once and
  then get stuck: the best waiting patterns are variations of it, and there are very many.
  A beam search has to spread over all sizes in turn, and overtakes them.
- Depth-first search found only 1,429 patterns in a minute, against 22,000 for best-first
  search. A pattern of size 20 can already be extended in over 100 ways, and each of the
  results has to be built, though most have too few instances. It saves little memory in
  return: after 900 patterns, it had at most 707 instance lists waiting, against 890 for
  best-first search, with about 42,000 instances each time.
- Random sampling does not get stuck on `small-labeled`. The best pattern after a minute
  saves 365 to 400 bits with the seeds 0 to 3, so it depends much on luck. A beam search
  found a better one.
- On `large-labeled`, a few small patterns with many instances take all the time in the
  other searches. Random sampling passes them by. It reaches size 17 but finds nothing
  better there, and misses the best small pattern.

The number of draws $m$ was chosen by trying four seeds each on `small-labeled`, for a
minute. These are the bits that the best patterns save:

| $m$ | Seed 0 | Seed 1 | Seed 2 | Seed 3 | Mean |
| --- | --- | --- | --- | --- | --- |
| 1 | 346 | 350 | 299 | 310 | 326 |
| 2 | 372 | 360 | 344 | 342 | 355 |
| 4 | 223 | 399 | 358 | 366 | 337 |
| 8 | 398 | 388 | 400 | 365 | 388 |
| 16 | 371 | 323 | 393 | 386 | 368 |
| 64 | 366 | 385 | 377 | 378 | 377 |

The default is 8. The seeds differ more than the values from 2 on, so this is no proof
that 8 is best. The search with 223 bits found only 312 patterns: it came to patterns of
25 edges with thousands of overlapping instances, and trying to improve the choice of
disjoint ones took over 10 seconds for some steps. With greedy selection alone, the same
search found 48,000 patterns and 374 bits.

[The benchmarks](../../benchmarks/README.md#ways-to-search) have more graphs.

### Initial Patterns

A search can start from **initial patterns** $P_1, \ldots, P_k$ that the user gives,
instead of from every single vertex and edge. It finds all instances of each one, and then
goes on as above. One at a time, all of them are added at the start. Breadth first, $P_i$
is added when the search comes to its size, before the patterns that are one smaller are
extended. If an extension gives $P_i$ again, it is recognized like any other pattern.

A single vertex is now extended by edges too. An edge at a single vertex $v$ is one step
if it and its other vertices have at most one label each. Undoing it leaves one vertex.
When the edge has several, each of them can be the one that stays, so an instance with a
single edge can have several steps back, one for each. Theorems 1, 2, 5 and 6 hold with
these steps too, because their proofs only need that undoing a step gives an instance one
smaller.

**Theorem 7 (what a search from initial patterns finds).** Let $Q$ be a pattern of which
some instance contains an instance of $P_i$. Then $P_i = R_0$, $R_1$, ..., $R_m = Q$ exist
such that $R_{j + 1} = R_j \oplus d_j$ for a place $d_j$. If $Q$ has $t$ disjoint
instances, so has every $R_j$.

*Proof.* Let $C$ be an instance of $P_i$ inside the instance $T$ of $Q$. If $T = C$, then
$Q = P_i$ by Theorem 1. Otherwise, a step of $T$ can be undone so that $C$ is still inside
what is left:

- If an element of $C$ has a label in $T$ that it does not have in $C$, remove that label.
  The element keeps those of $C$.
- Otherwise, if an element of $T$ outside $C$ has two or more labels, remove one.
- Otherwise, $T$ has an edge outside $C$, because $T$ is connected and larger than $C$.
  Take $C$ as one node and every edge of $T$ outside $C$ as another, and join two nodes
  when they share a vertex. This graph is connected because $T$ is. A spanning tree of it
  has at least two leaves, so one is an edge $e$ of $T$. Remove $e$, with the vertices that
  only it touches. These are outside $C$, so they and $e$ have at most one label each, and
  what is left is connected.

What is left is an instance of a pattern one step smaller, from which this step leads back
to $Q$. Repeat this until only $C$ is left. Each $R_j$ has $t$ disjoint instances by
Theorem 4. $\blacksquare$

The other direction is clear: every pattern that the search builds has an instance that
contains one of an initial pattern. So the search finds exactly the patterns with enough
disjoint instances that contain an initial pattern. Their instance lists are complete by
Theorem 2, because the lists of the initial patterns are, so the first score of each is the
same as in the full search. The second stage of the [scoring](#scoring) can choose other
patterns, because it looks at the best of those that were found.

### Branch and Bound

Branch and bound skips a pattern $P$ when no pattern built from it can be among the best.
That needs a number that $L(Q) + L(D \mid Q)$ cannot go below for any $Q$ that contains
$P$ and is not larger than the size limit. It is in the libraries only, as
`search="branch-and-bound"`, and not in the command-line tools, because it helps in few
cases.

**What it can search.** The mode is lossless, and the data $D$ is a single undirected
graph with $n$ vertices and $m$ edges, without hyperedges, loops or parallel edges, and
with at most one label on each vertex and edge. Nothing else has been tried.

**What does not depend on the instances.** Say $Q$ has $p$ vertices and $q$ edges, and $k$
disjoint instances compress $D$. With single labels, $L(Q)$ depends only on $p$ and $q$.
The compressed graph has $n - kp + k$ vertices and $m - kq$ edges, and all its lengths
follow from these, except for the number and the places of the 1s in its incidence matrix:
an edge that has become a loop has one 1 instead of two.

**What does.** Say an instance $I$ has the degree sum $d$, over its vertices in $D$, and
$e$ edges of $D$ run between two of its vertices, $q$ of them those of $Q$. Then $e - q$
edges become loops at the vertex that replaces $I$, and $d - 2e$ ends of edges leave
$I$. Each of those ends costs $\lceil \lg p \rceil$ bits to say where it was attached,
and each loop costs $\lceil \lg \binom{p}{2} \rceil$ bits. A loop also saves bits in the
incidence matrix. The bits for the places of the 1s are concave in the number of 1s, so
with at most $\ell$ loops, each saves no more than the average when there are $\ell$.
Let $s$ be the largest such saving for any $k$, and let $B_k$ be the rest of the length,
with as few bits for the number of 1s as any number of loops allows. Then

$$L(Q) + L(D \mid Q) \ge B_k + \sum_{I} w(I), \qquad
w(I) = \lceil \lg p \rceil (d - 2e) + \left(\left\lceil \lg \tbinom{p}{2} \right\rceil - s\right)(e - q).$$

**From $P$ to $Q$.** Each instance of $Q$ contains an instance of $P$, and disjoint
instances contain disjoint ones ([Theorem 4](#building-patterns)). The instance of $P$ has
part of the degree sum $d$. The new vertices of all $k$ instances are different, so they
have at least the smallest degrees in $D$. If $Q$ has no new vertices, $e$ is known.
Otherwise $e$ is at least $q$, and at most the largest number of edges between the
vertices of any connected set of $p$ vertices that contains a given vertex of the
instance. These numbers are found once, before the search. The sets are listed while there
are few of them. For larger sets $S$, every edge inside $S$ is also inside all but two of
the $p$ sets $S \setminus \{v\}$, which limits their number by those for $p - 1$. As $w$
is linear in $e$, one of the two ends of its range gives the smallest value. An instance
of $P$ that cannot get $q$ edges inside is dropped.

**Which instances.** It is not known which $k$ instances $Q$ keeps, but they are disjoint.
Sort the instances of $P$ into groups by one of their own vertices, such as the one that a
certain vertex of $P$ maps to. Disjoint instances are in different groups. So the sum of
the $k$ smallest numbers, taking the smallest $w$ of each group, is a lower bound, and
there is none for more than the number of groups. This holds for every vertex of $P$, and
also for groups by a **hub**, a vertex that many instances share. A pattern is skipped
only if for each $p$ and $q$ that $Q$ can have, and each $k$, one of these ways to sort
gives more bits than the threshold.

**The search.** A [beam search](#beam-search) of width 50 comes first. The threshold is
the score of the last of its `top_k` best patterns, or $L(D)$ if it has fewer, and it goes
down when better patterns turn up. Then patterns are extended size by size, and each new
one is tested *before* its instances are collected. Those that fail are neither scored nor
extended. The bound is the same for every way to build $Q$, and every pattern on the way
to one of the best passes the test, so by [Theorem 3](#building-patterns) all of the best
patterns are found. Their scores are at least the true ones for any method of choosing
instances, so the result is that of a full search with the same method. The exception is
the default two-stage [scoring](#scoring), in place of which all remaining patterns get
the better method at once.

This is what is left of some searches for the best pattern. *Full* is the breadth-first
search with its default settings, and the times are in seconds, in C++:

| Graph | Largest size | Patterns scored | Of | Time (s) | Full (s) | Bits saved | Full |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `toy-labeled` | 5 | 79 | 457 | 0.1 | 0.1 | 141 | 141 |
|  | 7 | 167 | 1,384 | 0.2 | 0.3 | 141 | 141 |
|  | 9 | 1,748 | 1,924 | 0.7 | 0.5 | 142 | 142 |
| `small-labeled` | 4 | 87 | 1,341 | 0.6 | 0.5 | 267 | 267 |
|  | 5 | 267 | 7,514 | 1.4 | 2.8 | 318 | 318 |
|  | 6 | 1,007 | 40,988 | 4.7 | 16.8 | 350 | 350 |
|  | 7 | 3,895 | 212,466 | 14.4 | 107.6 | 397 | 366 |
| `large-labeled` | 3 | 62 | 272 | 22.3 | 11.0 | 19,602 | 19,602 |

- It helps when a graph has many different patterns with few instances each, up to a size
  limit of about 7. In `small-labeled` with size 7, it takes a seventh of the time and finds
  a better pattern, which the first stage of the scoring in the full search passes over.
- It costs more than it saves when the full search is fast anyway, or when the time goes
  to instances and not to patterns, as in `large-labeled`.
- The bound gets weaker with a larger limit, because a few instances that could still grow
  alike might save a lot. Size 9 in the toy example is already too much. Without a limit it
  would cut off nothing, so `max_size` is required.
- A `top_k` of 10 costs a little: 1,748 patterns instead of 1,007 with size 6.

To look for a good pattern without a proof that it is the best, a beam search is faster and
goes further.

### Recognizing Duplicates

There are five **duplicate checks**. All give the same answers. By default, the miner
[picks between two of them](#picking-a-check) for each pattern it builds.

| `duplicates` | Decides by | Keeps for each known pattern | Collects the instances of duplicates |
| --- | --- | --- | --- |
| `canonical` | comparing [canonical forms](encoding.md#canonical-forms) | its canonical form | no |
| `isomorphism` | an isomorphism test with each known pattern that has the same counts, labels and degrees | its graph | no |
| `smallest` | comparing smallest instances | one instance | yes |
| `lookup` | looking up one instance of the new pattern | all its instances | no |
| `backward` | taking one step back from known patterns | one instance | no |

The last three need neither isomorphism tests nor canonical forms, because the data
decides for them. By Theorem 1, two patterns are the same if their instance lists have
the same smallest member in some fixed order (`smallest`), or if any one instance of the
new pattern is an instance of the known one (`lookup`). The backward test rests on this:

**Theorem 5 (the backward test).** Let $C$ be any one instance of a pattern $Q$ that is
one step larger than $P$. An orbit $O$ of places on $P$ gives $Q$ exactly when $C$ has a
step $s$ such that $C - s \in I(P)$ and the place of $s$, read through the stored embedding
of $C - s$, is in $O$.

*Proof.* If $O$ gives $Q$, then $C \in X(O)$ by Theorem 2, so $C = C' + s$ with
$C' \in I(P)$ and the place of $s$ in $O$. Conversely, if there is such a step, $C$ is in
$X(O)$. So the pattern that $O$ gives shares the instance $C$ with $Q$, and by Theorem 1
they are the same. $\blacksquare$

So before $P$ is extended, the miner marks the places on $P$ that lead to known patterns.
It takes one step back from one instance of each known pattern, in every way, and looks
up what is left in $I(P)$. A marked place is skipped before its pattern is even built.

#### Picking a Check

The time that two of the checks take depends on different things:

- `smallest` collects the instances of the new pattern, so it takes time for every
  instance. With only a few, nothing is faster.
- `backward` takes about the same time for a pattern with a million instances as for one
  with two. But for each known pattern it has to take every step back, and for each
  pattern being extended it has to make a table of all its instances.

The default, `duplicates="auto"`, chooses between them for each orbit. How many steps
the orbit has in the data is known before anything is built, and is what collecting the
instances costs. With fewer than 5 steps, `auto` uses `smallest`. With 5 or more, it asks
`backward` first, and `smallest` only if that finds nothing. The table of the pattern
being extended is made when the first such orbit needs it, and only patterns found with 5
or more steps are remembered for `backward`.

This misses no duplicate. If `backward` finds a known pattern, the answer is right by
Theorem 5. If it finds none, the pattern may still be one that it was not told about, but
then its instances are collected and `smallest`, which remembers every pattern, decides.

`auto` never uses the other three. `canonical` and `isomorphism` are fast only when there
are few patterns, and then `backward` is fast too. `lookup` has to remember every
instance, and was never the fastest.

### Automorphisms

Every check needs the automorphisms of the patterns, to find the orbits. A star with 10
equal leaves has $10! = 3{,}628{,}800$ of them, so the miner stores a small set that
generates the group. The generators come from ITGM's search for the canonical form
(`automorphisms="canonical"`) or from the instances (`"lookup"`):

**Theorem 6 (automorphisms from instances).** Let $Q = P \oplus d$, let $O$ be the orbit
of $d$, and let $g_0$ be an embedding of $Q$ onto an instance $C$. The automorphisms of
$Q$ are generated by

1. the automorphisms of $P$ that fix $d$, extended to leave the new vertices in place;
2. the swaps of two new vertices with the same role in the new edge and the same label;
3. for each step $s$ of $C$ with $C - s \in I(P)$ at a place in $O$, one automorphism
   $g_0^{-1} \circ g$, where $g$ is an embedding of $Q$ onto $C$ that sends the added step
   to $s$.

*Proof.* All of these are automorphisms of $Q$. For the third kind, choose an automorphism
$\alpha$ of $P$ that turns $d$ into the place of $s$. Then $f_{C - s} \circ \alpha$,
extended by sending the added step to $s$, is such a $g$.

Now let $\beta$ be any automorphism of $Q$. The embedding $g_0 \circ \beta$ sends the
added step to some step $s$ of $C$. As in the proof of Theorem 2, $C - s \in I(P)$ and the
place of $s$ is in $O$. So the third list has an automorphism $\gamma = g_0^{-1} \circ g$
for this $s$, and $\gamma^{-1} \circ \beta$ fixes the added step. Restricted to $P$, it is
an automorphism that fixes $d$. On the new vertices, it only exchanges vertices with the
same role and label. So it is a product of the first two kinds, and $\beta$ is a product
of all three. $\blacksquare$

Generators of the automorphisms that fix $d$ come from Schreier's lemma, and Sims' filter
keeps at most $n(n - 1)/2$ of them for a pattern with $n$ vertices. Swapping parallel
edges with the same labels moves no vertex, so such swaps are left out. The search starts
from single edges, whose automorphisms are swaps of vertices with the same role and
label.

### Scoring

A pattern's score depends on which disjoint instances compress the data, and
[choosing them](compression.md#choosing-the-instances) well is hard. By default the miner
scores every pattern with the `greedy` method, then scores the best 50 of each size again
with `auto`. In a [beam search](#beam-search), it is twice the beam width if that is more.
The setting `rescore` changes that number, and if more than that many patterns
are asked for, it is as many. A pattern that `greedy` rates far too low can be missed. Only
`selection="exact"` guarantees the true best patterns.

This is what the number costs and gains, in C++. The times are means of two runs, which
differ by up to a third:

| Graph | Largest size | Search | Bits saved: 10 | 50 | 100 | Time (s): 10 | 50 | 100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `small-labeled` | 5 | full | 318 | 318 | 318 | 1.6 | 1.9 | 2.4 |
| | 6 | full | 350 | 350 | 350 | 11.7 | 18.3 | 17.3 |
| | 10 | beam | 350 | 382 | 382 | 5.8 | 6.1 | 8.0 |
| `large-labeled` | 3 | full | 19,602 | 19,602 | 19,602 | 6.0 | 12.7 | 18.3 |
| `large-multi-labeled` | 3 | full | 3,596 | 3,596 | 3,596 | 6.6 | 14.5 | 22.8 |

Scoring more patterns again helps where a size has many patterns and `greedy` does not
order them well, which is usual for larger patterns. On the large graphs, the best small
patterns are clear anyway, and choosing among their many instances takes twice as long
for nothing. There, `rescore=10` or `selection="greedy"` saves time.

`auto` never gives a worse score than `greedy`, so the patterns that are scored again only
move up. If they are no more than a beam extends, the beam extends the same patterns as
without a second stage, and only the final ranking gains. So a beam search scores more of
them again. These are the best patterns if the second stage is for as many patterns as the beam
extends, twice as many and four times as many. The first graph is searched up to size 10
and the random ones, called by their numbers of vertices, edges and labels, up to size 9:

| Graph | Beam width | Bits saved: same | Twice | 4 times | Time (s): same | Twice | 4 times |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `small-labeled` | 10 | 350 | 382 | 350 | 1.2 | 1.8 | 1.7 |
| | 50 | 382 | 382 | 382 | 6.2 | 7.4 | 11.9 |
| 150, 300, 4 | 10 | 487 | 487 | 487 | 2.5 | 3.2 | 4.3 |
| | 50 | 487 | 489 | 506 | 11.2 | 15.2 | 18.3 |
| 100, 180, 2 | 10 | 769 | 868 | 868 | 42.3 | 56.5 | 67.4 |
| 100, 200, 3 | 50 | 612 | 612 | 612 | 47.3 | 70.4 | 80.2 |

In 12 other comparisons of this kind, all three found equally good patterns.
A better second stage does not always lead to a better end, because the beam also loses
patterns that it would have extended otherwise.

Whether a pattern has 2 disjoint instances is decided exactly. For a larger minimum, the
miner accepts a pattern as soon as it finds enough instances greedily and otherwise
searches exactly, within a limit on the steps. If that gives no answer, it keeps the
pattern, so none is dropped wrongly.

Growing a pattern can make its score better or worse, so a poor score is no reason to
drop a pattern: it may lead to a good one.

### Filtering

A user's [filter](../guide/mining.md#filter) can **prune** patterns: they are neither
reported nor extended. A pattern $P$ is then found exactly when some sequence of patterns
leads to it, starting from a single edge (or a single vertex, for patterns without edges,
or an [initial pattern](#initial-patterns) if there are any), each one step larger than the one before, with none of them pruned, $P$ included, and all
having enough instances.

*Proof.* A pattern that is found was extended from one that was found and not pruned, so
such a sequence exists. For the other direction, go along the sequence. If $Q$ is found and
not pruned, its instance list is complete by Theorem 2, which uses
only the list of the pattern being extended. Every place on $Q$ is tried, so the next
pattern in the sequence is built. A duplicate check only decides whether it was built
before, by comparing it with patterns of the same size that were, and those include the
pruned ones. $\blacksquare$

So the result depends on neither the order of the search nor the duplicate check. A pruned
pattern can still be part of a larger one that is found, if that one can be built another
way. When a rule has the property that every pattern containing a forbidden one is forbidden
too, such as "no vertex has label $x$", there is no other way, and pruning loses nothing that
the rule allows. Dropping patterns with fewer than `min_instances` disjoint instances is
such a rule.

### Collections of Graphs

When the data is a collection of graphs $D_1, \ldots, D_m$, a pattern is scored on the
whole collection, as [Graph Compression](compression.md#collections-of-graphs) describes:
$L(H)$ is paid once, and only the graphs that the pattern makes shorter are compressed by
it. The best pattern is still the one with the smallest $L(H) + L(D \mid H)$.

The search itself does not change. It grows its patterns in the **joined graph**, which
has all graphs of the collection side by side. A pattern is connected, so each of its
instances lies inside one graph, and the instances in the joined graph are those in
$D_1$, those in $D_2$, and so on. All theorems on this page hold for the joined graph, so
nothing is missed. Only the scoring has to know where one graph ends and the next begins:

- Instances in different graphs share no vertex. The disjoint instances are chosen in each
  graph by itself, as if it were alone, and then the graphs to compress.
- A pattern's score is proven to be the best only if the choice of instances is proven to
  be the best in every graph that has the pattern.

So choosing instances takes little time in a collection of small graphs. Mining 10,000
graphs of 10 to 30 vertices up to size 3 took 21 seconds, and the time grows about as fast
as the number of instances ([benchmarks](../../benchmarks/README.md#collections)).

Two minimums can be set:

- `min_instances` counts disjoint instances in the whole collection. One in each of two
  graphs is enough for 2.
- `min_graphs` counts the graphs that have an instance at all. This is the pattern's
  **support** in the collection.

**Theorem 8 (too few graphs).** If $P \oplus d$ has an instance in $g$ graphs of a
collection, so has $P$, in at least the same graphs.

*Proof.* Each instance of $P \oplus d$ contains one of $P$, which is in the same graph.
$\blacksquare$

So dropping a pattern that is in too few graphs drops nothing larger that is in enough of
them, just as with `min_instances`.

Most miners of graph collections, such as gSpan, look for the *frequent* patterns: all
those with a support of at least some minimum. ITGM uses the support only as a filter, and
does not rank by it. Support says how common a pattern is and not how much it explains: a
single edge has the largest support in most collections, and a large pattern that fills a
third of the graphs can save far more bits. Support also counts a graph once, however many
instances it has, while each of these can save bits. The minimum is 1 unless the user
sets another, so that a pattern with many instances in a single graph is found too.

### Memory and Disk

The instance lists grow the fastest with the size of the patterns. A search with a
results folder keeps them in files, one for each size, and has only the list it is
extending and those it is building from it in memory. The patterns, the best scores and
what the duplicate check keeps stay in memory, so with `lookup`, which keeps every
instance of the new size, the disk saves less.

Without a `max_size`, the search decides before each size whether it is sure to fit. Let
$t$ be the number of steps that can be taken from the instances of size $N$, summed over
all of them. Every instance of size $N + 1$ is reached by at least one of these, so there
are at most $t$. The search goes on if $t$ instances fit. Counting $t$ is much faster than
building the next size.

A search that extends [one pattern at a time](#one-pattern-at-a-time) can need any list
next, so it cannot work through its files in order. It keeps lists in memory as long as
they fit, and there are several ways to choose which ones go to the disk when they do not.
To compare them, the lists that greedy searches of 25 seconds made and used were recorded,
and then replayed with room for 1/16 of what all waiting lists take up at most. The table
shows the megabytes written and read:

| Graph | Search | Write all | Oldest first | Largest first | Worst first | Needed last |
| --- | --- | --- | --- | --- | --- | --- |
| `small-labeled` | best-first | 28.0 / 0.1 | 25.5 / 0.1 | 26.2 / 0.8 | 25.4 / 0.0 | 25.5 / 0.0 |
|  | depth-first | 5.5 / 0.2 | 2.0 / 0.2 | 5.4 / 3.7 | 3.2 / 1.3 | 2.2 / 0.1 |
|  | random | 23.4 / 0.0 | 19.3 / 0.0 | 21.6 / 2.3 | 20.5 / 0.9 | 19.3 / 0.0 |
| `large-labeled` | best-first | 21.3 / 0.7 | 19.6 / 0.7 | 19.6 / 0.8 | 18.8 / 0.0 | 19.6 / 0.0 |
|  | depth-first | 23.3 / 0.0 | 21.8 / 0.0 | 21.8 / 0.4 | 21.8 / 0.4 | 21.8 / 0.0 |
|  | random | 29.0 / 0.1 | 27.1 / 0.1 | 27.1 / 0.4 | 27.1 / 0.4 | 27.1 / 0.0 |
| `large-multi-labeled` | best-first | 25.8 / 0.2 | 23.8 / 0.2 | 24.1 / 0.4 | 23.7 / 0.0 | 23.8 / 0.0 |
|  | depth-first | 29.1 / 0.1 | 27.2 / 0.1 | 27.2 / 0.3 | 27.1 / 0.1 | 27.2 / 0.0 |
|  | random | 30.7 / 0.0 | 28.7 / 0.0 | 28.7 / 0.3 | 28.7 / 0.2 | 28.7 / 0.0 |

*Write all* writes every new list at once, and forgets the least recently used ones. The
others write a list only when it has to leave memory: the *oldest*, the *largest*, or the
one of the pattern that ranks *worst*. Writing the one that is *needed last* or never would
have to know the future, and shows how little a better choice can save.

Taking the oldest out first does about as well in every case. Most lists are never needed
again, because the search does not come back to them before it is stopped, and
those that are needed are mostly new. Taking out the least recently used list gives the
same numbers, because a list is seldom used twice. All these searches write less than
1 MB per second, so the disk is not what slows them down.

ITGM therefore keeps up to 50,000,000 numbers, or 200 MB, in memory, and then writes the
oldest lists to a file of their own until half of that is left. Every five minutes, it
also writes everything that it needs to go on later: the lists that are only in memory,
the patterns and scores, and where the search is. The new files take the place of the old
ones all at once, so a crash at any moment leaves the last complete ones. If saving takes
long, it is done less often, so that it takes at most about 5% of the time. The files with
lists that nothing needs any more are removed then. If more than half of what the others
hold is not needed, the rest is copied to a new file.

A search that goes on later has to recognize the patterns that it found before. The
duplicate checks are not saved, because they can be larger than everything else. A
pattern that a check does not know is built, and then looked up by its smallest instance,
which is saved with every pattern and which no other pattern of its size has.

## Comparison

The five checks and `auto` searched eight graphs, with the same results on each. The full tables,
and how to run the comparison, are in
[the benchmarks](../../benchmarks/README.md#duplicate-checks). Recognizing duplicates
took these times, in seconds, with everything in memory:

| Graph | `auto` | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- | --- |
| `karate` | 0.03 | 0.01 | 0.00 | 1.21 | 0.38 | 0.04 |
| `small-labeled` | 0.67 | 2.53 | 3.15 | 1.11 | 0.70 | 0.60 |
| `toy-labeled` | 0.86 | 4.56 | 3.38 | 0.88 | 1.06 | 1.41 |
| `toy-multi-labeled` | 0.43 | 1.66 | 1.06 | 0.25 | 0.54 | 0.97 |
| `large` | 0.05 | 0.00 | 0.00 | 0.55 | 0.25 | 0.05 |
| `large-labeled` | 0.06 | 0.05 | 0.05 | 0.53 | 0.27 | 0.06 |
| `large-multi-labeled` | 0.23 | 0.40 | 0.44 | 1.81 | 0.90 | 0.21 |
| `general` | 0.17 | 1.38 | 1.24 | 0.11 | 0.39 | 0.73 |

These include building the graphs and collecting the instances of duplicates. What
matters is how many patterns there are and how many instances each has:

- **Many instances** (`karate`, `large-labeled`, `large-multi-labeled`): `smallest`
  collects every duplicate's instances before it throws them away, and `lookup` puts
  every instance in a table. The other three look at patterns only, or at one instance
  of each, and take almost no time.
- **Many patterns with few instances** (`toy-labeled`, `toy-multi-labeled`, `general`):
  here most patterns that are built have too few instances and are dropped, but they
  still have to be remembered. `canonical` and `isomorphism` work on the graph of every
  one of them, and are the slowest. Collecting a few instances is cheap, so `smallest`
  is the fastest.
- **Both** (`small-labeled`): `backward` is the fastest.

`auto` was within 0.2 seconds of the fastest on every graph, and `backward`, the best
single check, within 0.8 seconds. `auto` used at most 17 MB on the graphs with many
patterns and few instances, where `backward` used up to 26 MB. The checks that keep
graphs also take the most memory when there are many patterns, up to 202 MB against 7 MB
for `smallest`, and `lookup` when there are many instances.

The disk changes none of this: a search reads and writes the same instances whichever
check it uses. On these small searches it lowered the peak memory by at most 10 MB.
Where the automorphisms come from matters little too: finding them took at most 0.7
seconds with either source on the four graphs compared.

## Prior Work

Recognizing a pattern by a shared instance (Theorem 1, and the checks `lookup` and
`smallest` in slightly different forms) was published by C. Borgelt and M. Fiedler,
[Graph Mining: Repository vs. Canonical Form](https://borgelt.net/papers/gfkl_07.pdf)
(2007). They keep one instance of each known pattern and compare it with all instances of
the new one. That equivalent places have to be extended together (Theorem 2) is used by
M. Kuramochi and G. Karypis in SIGRAM, *Finding Frequent Patterns in a Large Sparse Graph*
(2005). A literature search did not find the backward test (Theorem 5) or automorphisms
from lookups (Theorem 6), but it could not follow every paper that cites these two.

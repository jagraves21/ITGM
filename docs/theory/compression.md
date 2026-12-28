# Graph Compression

The [graph codes](encoding.md) give the description length $L(H)$ of a pattern
$H$. The Minimum Description Length (MDL) principle looks for the pattern that
minimizes

$$L(H) + L(D \mid H),$$

where $L(D \mid H)$ is the length of a description of the data graph $D$ that may
use $H$. ITGM describes $D$ given $H$ by **compressing** it: each of a set of
copies of $H$ in $D$ is replaced by a single new vertex, and the result is
encoded with the graph codes. This page defines the three ways ITGM compresses,
with two codes for the lossless one:

| Mode | Edges at an Instance | Lossless? |
| --- | --- | --- |
| [Collapsing](#collapsing-compression) | moved to the new vertex; identical ones merge and loops are dropped, unless the data's type allows parallel edges and loops | no |
| [Non-collapsing](#non-collapsing-compression) | moved to the new vertex, every one kept | no |
| [Lossless](#lossless-compression) | as in non-collapsing, plus where each one was attached inside the instance | yes |
| [Lossless with port labels](#port-labels) | as in non-collapsing, with where each one was attached written into its labels | yes |

It then compares them, and lists the [weaknesses and
biases](#weaknesses-and-biases) of each, with experiments.

The two lossy modes follow the compression described for SUBDUE in Section 7.1
of the dissertation. Lossless compression with port labels follows the
multi-label scheme of Section 7.2, with four fixes, and the default lossless
mode sends the same information separately;
[Two Lossless Codes](#two-lossless-codes-attachments-and-port-labels) compares
them.

## Instances

An **instance** of a pattern $H$ in a data graph $D$ is a copy of $H$ inside
$D$: a one-to-one map $f$ from the vertices of $H$ to vertices of $D$, and from
the edges of $H$ to edges of $D$, such that

- each edge of $H$ maps to an edge of $D$ of the same kind (undirected or
  directed) whose vertices (or tail and head) are exactly the images of its own;
- each vertex and edge of $D$ in the instance has the same labels as the vertex
  or edge of $H$ it plays, or more labels if that part of $D$ is multi-labeled.

The data may have more edges among the instance's vertices than $H$ has; those
are not part of the instance. A pattern vertex $x$ is said to be **played** by
$f(x)$.

Compression uses a set $\mathcal{I}$ of instances that do **not overlap**: no
two share a vertex, and so no two share an edge. Edges *between* instances are
allowed. [Choosing the Instances](#choosing-the-instances) covers how to pick
$\mathcal{I}$; until then it is given.

## The Example

The labeled mixed multigraph $M$ of the dissertation's Examples 7.1 and 7.4
([`compression-data`](../examples/compression-data/)) and the pattern $M'$
([`compression-pattern`](../examples/compression-pattern/)), with vertices
$w, x, y, z$:

![The data graph compression-data](../examples/compression-data/compression-data.svg)

![The pattern compression-pattern](../examples/compression-pattern/compression-pattern.svg)

$M'$ has three instances in $M$: $M'_1$ on $a, b, c, d$, $M'_2$ on $c, d, e, f$,
and $M'_3$ on $h, i, j, k$ (shaded). $M'_1$ and $M'_2$ overlap, so the examples
below compress $M$ by $\mathcal{I} = \lbrace M'_1, M'_3 \rbrace$, in which
$a, b, c, d$ play $w, x, y, z$, and so do $h, i, j, k$.

$M$ is a mixed graph with one label on every vertex and edge, no loops and no
parallel edges. Sent with its own code, $L(M) = 201$ bits, and the pattern,
sent with the same code (a mixed graph, so $1$ bit more than its own minimal
type), takes $L(M') = 51$ bits.

## Collapsing Compression

Compressing $D$ by $\mathcal{I}$ with **collapsing compression**:

1. Each instance $H_i$ is replaced by a new vertex $v_i$ labeled $\Lambda$, a new
   vertex label. The edges of $H_i$ are removed.
2. Every other edge with a vertex in $H_i$ is moved to $v_i$: each of its
   vertices in $H_i$ is replaced by $v_i$. An edge with vertices in several
   instances is moved to each of their new vertices.
3. If the data's type has no loops, the edges that became loops are dropped. If
   it has no parallel edges, edges that became identical (the same vertices, or
   tail and head, and the same labels) are merged into one. Edges that became
   parallel but have different labels are all kept, and the compressed graph
   becomes a multigraph.

The compressed graph has the data's type, except that its vertices are labeled
(so that $\Lambda$ can mark the new vertices; unlabeled vertices get the label
$0$) and that it may become a multigraph in step 3.

Compressing $M$ ([`compression-collapsing`](../examples/compression-collapsing/)):

![M compressed with collapsing compression](../examples/compression-collapsing/compression-collapsing.svg)

The undirected edge $ad$ became a loop on $v_1$ and was dropped, since $M$ has no
loops. The two arcs from $g$ to $h$ and $i$ both became $g \to v_3$ labeled
$\omega$ and were merged. $L(M \mid M') = 57$ bits.

## Non-Collapsing Compression

**Non-collapsing compression** does steps 1 and 2 only: every edge is kept,
however many end up parallel and whether or not they are loops. The compressed
graph is therefore always a multigraph with loops, with labeled vertices, and
otherwise of the data's type.

Compressing $M$ ([`compression-non-collapsing`](../examples/compression-non-collapsing/)):

![M compressed with non-collapsing compression](../examples/compression-non-collapsing/compression-non-collapsing.svg)

This is Figure 7.1 of the dissertation. The loop on $v_1$ and both arcs from $g$
to $v_3$ stay. $L(M \mid M') = 72$ bits.

## Lossless Compression

Neither lossy mode can be undone: given the compressed graph and the pattern,
an edge at $v_1$ does not say which vertex of $M'_1$ it was attached to. The
arcs $e \to v_1$ and $f \to v_1$ could have gone to any of $w, x, y, z$.

**Lossless compression** sends the non-collapsing graph, followed by its
**attachments**, which record exactly what non-collapsing compression lost:

- **Ends.** For each edge of the compressed graph and each $\Lambda$ vertex $v_i$
  on it, the set of pattern vertices that the edge was attached to in $H_i$.
  A directed edge has separate ends for the $\Lambda$ vertices in its tail and
  in its head.
- **Extra labels.** In a multi-labeled part, the labels that each vertex and edge
  of each instance has beyond the pattern's.

The receiver rebuilds $D$ by replacing each $\Lambda$ vertex with a copy of
$H$, attaching each edge to the pattern vertices its ends name, and adding the
extra labels. Rebuilding gives back $D$ exactly, up to the numbering of its
vertices.

### The Header

How many attachments are possible depends on the data: without hyperedges, an
end on an ordinary edge is one pattern vertex, but with them it can be any
non-empty set of pattern vertices. The receiver has to know which. The data's
declared type cannot answer this, because a graph can be declared as a more
general type than it needs, and it would then pay for possibilities it never
uses ([below](#why-the-header-is-needed)).

So the codeword starts with a **header**, one bit for each of these questions
about the data that its declared type leaves open:

| Question | Sent When the Type Allows |
| --- | --- |
| Does it have loops? | loops |
| Does it have hyperedges? | hyperedges |
| Does any vertex have more than one label? | multi-labeled vertices |
| Does any undirected edge have more than one label? | multi-labeled undirected edges |
| Does any directed edge have more than one label? | multi-labeled directed edges |

The rest of the codeword uses the answers, not the declared type. The header has
0 to 5 bits. Their number depends only on the declared type, so every pattern
and every choice of instances pays the same. A simple graph with at most one
label per part has an empty header.

### Sending the Attachments

The codeword is the header, then the compressed graph's codeword, then the
attachments. The attachments are in the order of the compressed graph's canonical
form, which both sides know at that point.

**Ends** are sent edge by edge, and within an edge by increasing vertex number
(the tail's $\Lambda$ vertices, then the head's). An end is a non-empty set $S$
of the $p = \lvert V(H) \rvert$ pattern vertices. Its size is limited by what
the header says the data contains:

| Edge | Sizes of $S$ |
| --- | --- |
| undirected, between two or more vertices, no hyperedges | $1$ |
| undirected loop on $v_i$, no hyperedges | $1$ or $2$ ($2$ only, if the data has no loops) |
| undirected, hyperedges allowed | $1$ to $p$ (from $2$ for a loop, if the data has no loops) |
| directed, no hyperedges | $1$ |
| directed, hyperedges allowed | $1$ to $p$ |

If $N$ sets are allowed, $S$ is sent as its index among them (sets ordered by
size, then by [subset rank](encoding.md#subset-code)) in the fixed-length code
$U_N$, $\lceil \lg N \rceil$ bits. For a graph without hyperedges, an end on an
ordinary edge costs $\lceil \lg p \rceil$ bits.

**Extra labels** are sent for each $\Lambda$ vertex, in order, and each pattern
vertex and then pattern edge in a part that the header says is multi-labeled,
unless the pattern element already has all $a$ labels of its alphabet: one bit saying whether the instance's
element has extra labels, and if it has $e \ge 1$ of them, $e - 1$ in $U_a$ and
the set's rank among the $\binom{a}{e}$ sets of $e$ of the labels the pattern
element lacks.

### Example

$M$'s compressed graph is the non-collapsing graph above, and its attachments
are:

| Edge | End | Allowed Sets | Bits |
| --- | --- | --- | --- |
| loop $v_1$ ($\omega$) | $\lbrace w, z \rbrace$ | the $\binom{4}{2} = 6$ pairs ($M$ has no loops) | 3 |
| $e \to v_1$ ($\sigma$) | head: $\lbrace y \rbrace$ | $4$ | 2 |
| $f \to v_1$ ($\tau$) | head: $\lbrace z \rbrace$ | $4$ | 2 |
| $g \to v_3$ ($\omega$) | head: $\lbrace w \rbrace$ | $4$ | 2 |
| $g \to v_3$ ($\omega$) | head: $\lbrace x \rbrace$ | $4$ | 2 |

$M$ is not multi-labeled, so there are no extra labels. Its type allows no loops,
hyperedges or multi-labels, so the header is empty. The attachments take 11 bits,
and $L(M \mid M') = 72 + 11 = 83$ bits.

### Why the Header Is Needed

Viewing a graph as a more general type changes the length of its codeword by a
constant ([Views](encoding.md#views)), so the best pattern should not depend on
the type the data is declared to have. Compression has to keep this property, and
a code that takes the possible attachments from the declared type does not. For a
pattern with 4 vertices, an end on an ordinary edge would cost

- $\lceil \lg 4 \rceil = 2$ bits in data declared as a graph, but
- $\lceil \lg (2^4 - 1) \rceil = 4$ bits in the same data declared as a
  hypergraph.

The extra cost is 2 bits per end, which is not a constant: it grows with the
number of ends, and with the size of the pattern. Experiment 9 of
[`compression-experiments.py`](compression-experiments.py) compresses a random
graph with five planted 8-vertex paths by the whole paths, their halves or their
quarters:

| Pattern | Ends | Simple Graph | Hypergraph, No Header | Hypergraph, Header |
| --- | --- | --- | --- | --- |
| path, $p = 2$ | 176 | 6,431 | **6,607** | 6,432 |
| path, $p = 4$ | 156 | **6,350** | 6,662 | **6,351** |
| path, $p = 8$ | 144 | 6,395 | 7,118 | 6,396 |

Without the header, declaring the same data as a hypergraph changes the best
pattern from $p = 4$ to $p = 2$. With it, every score goes up by the same 1 bit.
Extra labels have the same problem, since each instance would pay to say that its
elements have none, and so do port labels ([below](#port-labels)).

With the header, for any two types that the data belongs to, $L(H) + L(D \mid H)$
differs by the same number of bits for every pattern and every choice of
instances. The tests check this on random graphs, for both lossless modes and
non-collapsing compression. Two conditions from [Views](encoding.md#views) carry
over: an unlabeled part must have no unused labels in its alphabet, and data with
no edges at all is viewed as undirected. Collapsing compression does not have the
property, by design
([below](#the-declared-type-changes-the-best-pattern-under-collapsing)).

### A Multi-Labeled Example

The dissertation's Example 7.5: $M$ has vertices $a, \ldots, g$ labeled
$\lbrace \alpha \rbrace$, $\lbrace \beta \rbrace$, $\lbrace \gamma, \delta \rbrace$,
$\lbrace \alpha \rbrace$, $\lbrace \beta \rbrace$, $\lbrace \gamma \rbrace$,
$\lbrace \delta \rbrace$, undirected edges $ag$, $ac$ and $dg$ labeled
$\lbrace \omega \rbrace$, and arcs $ba$, $bc$, $ed$ labeled $\lbrace \tau \rbrace$,
$ca$, $fd$ labeled $\lbrace \sigma \rbrace$ and $ef$ labeled
$\lbrace \tau, \psi \rbrace$. The pattern has $x \mapsto \lbrace \alpha \rbrace$,
$y \mapsto \lbrace \beta \rbrace$, $z \mapsto \lbrace \gamma \rbrace$ and arcs
$yx$, $yz$ labeled $\lbrace \tau \rbrace$ and $zx$ labeled
$\lbrace \sigma \rbrace$, with instances on $a, b, c$ and on $d, e, f$.

Lossless compression leaves $g \mapsto \lbrace \delta \rbrace$, $v_1$ and $v_2$,
with the edges $g v_1$ (end $\lbrace x \rbrace$), the loop $v_1$ (end
$\lbrace x, z \rbrace$, from $ac$) and $g v_2$ (end $\lbrace x \rbrace$). The
extra labels are $\delta$ on the vertex playing $z$ in the first instance and
$\psi$ on the edge playing $yz$ in the second. Both of the dissertation's
problems with this example are gone: $c$ is removed with its instance (its
$\delta$ is an extra label), and the leftover $\psi$ is attached to the pattern
edge $yz$ itself rather than to a loop that would look like a separate edge.

## Two Lossless Codes: Attachments and Port Labels

Section 7.2 of the dissertation makes compression lossless another way: it
writes the attachments into the compressed graph itself, as new edge labels.
ITGM implements both, as the modes `lossless` (attachments, the default) and
`lossless-ports` (port labels). Both rebuild $D$ exactly. They differ in what
they cost and in what the compressed graph shows, and which one is better
depends on what the compressed graph is for.

### Port Labels

Each pattern vertex $x$ becomes a new edge label, its **port**, and an edge at
$v_i$ gets the ports of the pattern vertices it was attached to. In $M$, the arc
$e \to v_1$ becomes $e \to v_1$ labeled $\lbrace \sigma, y \rbrace$. Working
through Section 7.2 found four cases where plain ports cannot be decoded:

1. A directed edge with both ends in instances: a loop on $v_1$ labeled
   $\lbrace w, z \rbrace$ could be $w \to z$ or $z \to w$, and an arc $v_1 \to v_2$
   labeled $\lbrace x, y \rbrace$ does not say which end had $x$.
2. An undirected edge between two instances, $v_1 v_2$ labeled
   $\lbrace x, y \rbrace$, does not say which instance had $x$; no label set on
   one undirected edge can.
3. Extra labels of an instance edge go on a loop that is identical to the loop
   left by a separate parallel edge.
4. Extra vertex labels are tied to $v_i$ by putting $v_i$, a vertex, into a
   label set.

`lossless-ports` fixes all four within labels:

- **Tail and head ports.** A directed edge has two ports per pattern vertex, one
  for each side (fixes 1).
- **Bridges.** When the instances on one side of an edge have different port
  sets, the edge goes to a new vertex labeled $\beta$, which is joined to each
  instance by one edge carrying that instance's ports (fixes 2).
- **Pattern-edge labels.** Extra labels of an instance edge go on a loop at
  $v_i$ that also carries a new label naming the pattern edge (fixes 3).
- **Vertex-label copies.** Extra vertex labels go on a loop at $v_i$ as copies
  of the vertex labels, with the port of the pattern vertex (fixes 4).

Pattern-edge labels and vertex-label copies are new labels in the edge alphabets,
so every edge pays for them. They are added only when the data really has
multi-labels, which the receiver learns from the same [header](#the-header) as
with attachments. If the type is mixed with multi-labeled vertices, the header has
a sixth question, whether all edges are directed, because the vertex-label copies
go on undirected loops unless they are.

The compressed graph is then a multi-labeled multigraph with loops: an edge part
that was unlabeled in the data is first viewed as labeled with label $0$, and
every edge part gets the new labels. For $M$, the vertex alphabet gains
$\Lambda$ and $\beta$, the undirected alphabet goes from 1 to 5 labels and the
directed one from 3 to 11, and $L(M \mid M') = 114$ bits, against 83 with
attachments.

### What Each Costs

Experiment 8 of [`compression-experiments.py`](compression-experiments.py)
compares the two codes on the graphs of the other experiments:

| Data, Pattern | Attachments | Port Labels | Difference | Per Edge of $D$ |
| --- | --- | --- | --- | --- |
| $M$, $M'$ (the example) | 83 | 114 | 31 | 2.21 |
| K4 ring, K4 | 195 | 271 | 76 | 1.19 |
| K4 ring, 4 vertices | 606 | 842 | 236 | 3.69 |
| planted paths, $p = 2$ | 6,627 | 7,971 | 1,344 | 3.36 |
| planted paths, $p = 8$ | 6,328 | 9,033 | 2,705 | 6.76 |

Attachments were shorter in every case tried, for two reasons.

**Every edge pays for ports.** The ports are labels, so they make the label
alphabets bigger and every edge part multi-labeled. The label code of every
edge then gets longer, including edges far from any instance. Adding random
edges away from the instances of the $p = 4$ paths shows it: each added edge
widens the gap by about 4 bits.

| Edges of $D$ | Attachments | Port Labels | Difference |
| --- | --- | --- | --- |
| 400 | 7,095 | 8,923 | 1,828 |
| 600 | 10,533 | 13,166 | 2,633 |
| 800 | 13,970 | 17,406 | 3,436 |
| 1,200 | 20,846 | 25,890 | 5,044 |

Attachments cost bits only at the instances: $\lceil \lg N \rceil$ per end, or
0 bits where only one set is allowed. On large sparse data, the port labels'
cost on edges that never touch an instance can be enough for a pattern to lose
to no compression at all.

**Bridges make the length depend on the mapping.** An instance is a map from
the pattern's vertices to the data's vertices, and a symmetric pattern has
several maps onto the same vertices. Ports need a bridge only when an edge joins
two instances at different pattern vertices, so the choice of map decides how
many bridges there are. In experiment 8, ten paths $a - b - c$ are joined in a
chain, each $c$ to the next $a$:

| Mapping | Attachments | Port Labels |
| --- | --- | --- |
| every path $a, b, c \mapsto x, y, z$ (every link joins $z$ to $x$) | 278 | 561 |
| every other path backward (links join $z$ to $z$ or $x$ to $x$) | 278 | 322 |

With port labels, the same instances score 561 or 322 bits depending only on
an arbitrary choice that has nothing to do with the data. A miner using them
would have to search over the maps too, or its scores would be noisy. With
attachments, an end costs the same whatever pattern vertex it names, so the
length does not depend on the map.

**Attachments are never ambiguous.** Both sides know the compressed graph
before the attachments, including which $\Lambda$ vertices are on each edge and
in what order, so ends need no labels and no bridges. Lossless compression is
then exactly the non-collapsing graph plus what non-collapsing compression
loses (and the header), so

$$L_{\text{lossless}}(D \mid H) = L_{\text{non-collapsing}}(D \mid H) + L(\text{header}) + L(\text{attachments}),$$

and the cost of being lossless can be read off directly.

### What Port Labels Offer

Port labels have one real advantage: **the compressed graph is complete on its
own**. It is an ordinary graph, so it can be stored in any graph format, drawn,
or handed to any graph tool, and it still holds everything needed to rebuild
$D$ (given the pattern, the data's type and the few answers in the header).
Attachments are a side record that only means something next to the
compressed graph and in its canonical order.

This matters most for **iterative (hierarchical) mining**, as SUBDUE does: find
the best pattern, compress, and mine the compressed graph again, so that later
patterns can contain $\Lambda$ vertices. With port labels, the second
iteration sees where edges attached inside the first pattern's instances, so a
second-level pattern can say "an edge to the $w$ of an instance". With
attachments, the second iteration mines the non-collapsing graph, where an edge
to $v_i$ says nothing about where it attached inside, and the attachments of
every level have to be kept and composed separately. It also means:

- Ports turn attachment information into labels that patterns can match, so
  instances that attach the same way look alike, and ones that attach
  differently look different. With attachments, those differences are invisible
  to the next level's patterns, and only their cost is counted.
- Bridges and extra-label loops become vertices and edges of the compressed
  graph, which the next level's patterns could match by accident. A miner would
  have to keep patterns from using them, or account for them.

### Choosing Between Them

For scoring patterns in one pass, attachments are the better code. They are
shorter in every case tried, their cost stays at the instances, and they do not
depend on how instances are mapped. Port labels are the right choice when the
compressed graph has to stand alone, and they are the more natural input for
iterative mining. A follow-up to the dissertation could study whether the two
can be combined: score with attachments, and add ports only to the graph that is
mined at the next level. It could also measure how much port information helps
second-level patterns, against what it costs.

## Description Lengths

$L(D \mid H)$ is the length of the compressed graph's codeword (plus, for
lossless compression, the header and its attachments). Before anything is sent, both sides
agree on the data's type and alphabets, the code settings and the mode, and the
pattern is sent first. From these the receiver knows the compressed graph's
code:

- **Alphabets.** The data's, with $\Lambda$ added to the vertex labels (after
  the label $0$, if the vertices were unlabeled).
- **Type.** The data's type, with labeled vertices; for non-collapsing and
  lossless compression, also with parallel edges and loops. Collapsing
  compression adds parallel edges only when needed, but that flag costs nothing
  (see [Views](encoding.md#views)).

The pattern is sent with the data's code, so that the receiver can read it
without being told its type; $L(H)$ is then at most a few bits more than with
the pattern's own code.

**Fast lengths.** A codeword's length depends only on a few counts of the graph
(numbers of vertices and edges, numbers of ones in the incidence matrices, and
the sizes of the label sets). Compression changes only the instances' vertices
and the edges at them, so ITGM counts the compressed graph by starting from the
data's counts (computed once per data graph) and adjusting them for those
elements alone. It never builds the compressed graph or its canonical form, and
the attachments' length needs only the sizes of the ends. One length costs time
in proportion to the instances and their degrees, not to the size of the data.

For $M$ and $M'$:

| Mode | $L(M')$ | $L(M \mid M')$ | $L(M') + L(M \mid M')$ | $L(M)$ |
| --- | --- | --- | --- | --- |
| collapsing | 51 | 57 | 108 | 201 |
| non-collapsing | 51 | 72 | 123 | 201 |
| lossless | 51 | 83 | 134 | 201 |
| lossless with port labels | 51 | 114 | 165 | 201 |

## Weaknesses and Biases

A lossy mode is not a description of the data: the information it drops is not
paid for, so $L(H) + L(D \mid H)$ can fall below $L(D)$ without $H$ describing
anything. Worse, what is dropped depends on the pattern, so the miner's ranking
of patterns is distorted, not just shifted. The experiments below measure these
effects on small graphs built so that everything else is equal.
[`compression-experiments.py`](compression-experiments.py) runs them; its
output is [`compression-experiments.txt`](compression-experiments.txt). All
lengths are in bits, with the default code settings.

### Collapsing Rewards Shared Neighbors

Collapsing merges the edges that an outside vertex has to several vertices of
one instance. Two graphs with 8 triangles, the same numbers of vertices and
edges and the same $L(D) = 602$: in one, each triangle vertex has its own
outside neighbor; in the other, the three vertices of each triangle share one
outside neighbor.

| Data | Collapsing | Non-Collapsing | Lossless |
| --- | --- | --- | --- |
| spread neighbors | 336 | 336 | 384 |
| shared neighbor | **163** | 336 | 384 |

Collapsing rates the triangle twice as good a pattern in the second graph,
because two thirds of the edges at each instance disappear. The same happens to
edges between two instances. So collapsing favors patterns whose instances sit
among **hubs** or **dense neighborhoods**, and patterns that cut a dense
region into pieces.

### Collapsing Rewards Sparse Patterns over Dense Instances

Edges among an instance's vertices that are not in the pattern become loops,
which collapsing drops when the data has no loops. Eight copies of $K_4$, with
patterns on the same 4 vertices of each:

| Pattern | Collapsing | Non-Collapsing | Lossless |
| --- | --- | --- | --- |
| $K_4$ | 216 | **216** | **232** |
| $C_4$ | 208 | 299 | 363 |
| path $P_4$ | 204 | 339 | 427 |
| star $K_{1,3}$ | 204 | 339 | 427 |
| 4 vertices, no edges | **185** | 452 | 612 |

$L(D) = 761$. Non-collapsing and lossless compression find $K_4$; collapsing
prefers every sparser pattern, and most of all the pattern with **no edges**,
which deletes all six edges of each $K_4$ for free. In a simple graph,
collapsing favors the sparsest pattern that spans a dense region: spanning
trees over cliques, and in the limit edgeless sets of vertices.

### The Declared Type Changes the Best Pattern under Collapsing

What collapsing drops depends on the type the data is declared to have, so the
same data can give different winners. The $K_4$ graph as a simple graph, and as
a simple graph that allows loops:

| Pattern | Collapsing (Simple) | Collapsing (Loops) | Lossless (Simple) | Lossless (Loops) |
| --- | --- | --- | --- | --- |
| $K_4$ | 216 | **216** | **232** | **233** |
| path $P_4$ | 204 | 250 | 427 | 428 |
| 4 vertices | **185** | 231 | 612 | 613 |

The graph codes do not have this problem: a different view of the data changes
every length by the same constant ([Views](encoding.md#views)). Neither do the
other modes. Non-collapsing compression never uses the type to drop anything, and
the lossless modes send a [header](#the-header), so allowing loops costs every
pattern the same 1 bit here. For collapsing compression, ITGM uses the data's
minimal type unless told otherwise, so the type stays fixed while mining.

### Lossy Modes Do Not Pay for Attachments

Both lossy modes drop where each edge was attached inside an instance. That
information costs about $\lg p$ bits per edge end, so a pattern with more
vertices drops more of it. Five paths of $p$ vertices planted in a random graph
with 200 vertices and 400 edges:

| $p$ | Collapsing | Non-Collapsing | Lossless | Ends at Instances | Attachments | Bits per End |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | 6587 | 6587 | 6627 | 40 | 40 | 1.00 |
| 3 | 6472 | 6472 | 6586 | 57 | 114 | 2.00 |
| 4 | 6341 | 6357 | 6511 | 77 | 154 | 2.00 |
| 6 | 6049 | 6128 | 6470 | 114 | 342 | 3.00 |
| 8 | 5679 | 5891 | 6328 | 146 | 437 | 2.99 |

(These are $L(D \mid H)$ alone.) The dropped attachments grow with $p$ and with
the number of edges at the instances, so both lossy modes favor **large
patterns** and patterns whose instances have **many edges to the rest of the
graph**: the more edges cross an instance's boundary, the more is dropped for
free.

### Lossy Modes Reward Vague Patterns

In multi-labeled data, a pattern may carry fewer labels than its instances. The
lossy modes delete the instances' extra labels with them, without paying for
them. Ten edges whose ends carry $\lbrace A, B \rbrace$ and
$\lbrace C, D \rbrace$, compressed by the specific pattern
$\lbrace A, B \rbrace - \lbrace C, D \rbrace$ or the vague pattern
$\lbrace A \rbrace - \lbrace C \rbrace$, with the same instances:

| Pattern | Collapsing | Non-Collapsing | Lossless |
| --- | --- | --- | --- |
| specific | 456 | 456 | **487** |
| vague | **449** | **449** | 560 |

The lossy modes prefer the vague pattern, because it is cheaper to send and
loses the labels $B$ and $D$ for free. Lossless compression pays for them as
extra labels and prefers the specific pattern. So the lossy modes favor
**under-labeled patterns**: the less a pattern says about its instances' labels,
the better it looks.

### Hyperedges Shrink

When several vertices of a hyperedge are in one instance, the compressed
hyperedge has fewer vertices, and so fewer ones in its incidence matrix. Ten
copies of the edge $\lbrace x, y \rbrace$ with a 3-vertex hyperedge that has
either both $x$ and $y$ or only $x$, in graphs with the same counts and
$L(D) = 410$:

| Data | Collapsing | Non-Collapsing | Lossless |
| --- | --- | --- | --- |
| two instance vertices in the hyperedge | **278** | **278** | **299** |
| one instance vertex in the hyperedge | 314 | 314 | 355 |

In the lossy modes, part of this gain is information lost: the compressed
hyperedge no longer says how many of its vertices were in the instance.
Lossless compression pays that back in the end's size, but it still gains,
because a set of two pattern vertices is cheaper to send than two separate
incidences. All three modes favor patterns that **absorb several members of
large hyperedges**; for the lossy modes the effect is larger.

### The Choice of Instances

The dissertation's Example 7.2 has four instances of a 3-vertex pattern, no two
disjoint, so each choice of $\mathcal{I}$ is a single instance:

| Instance | Collapsing | Non-Collapsing | Lossless |
| --- | --- | --- | --- |
| $M'_1$ on $a, b, c$ | 53 | 62 | 70 |
| $M'_2$ on $b, c, e$ | 53 | 62 | 74 |
| $M'_3$ on $b, d, e$ | 62 | 62 | 70 |
| $M'_4$ on $c, e, f$ | 62 | 62 | 70 |

Non-collapsing compression gives the same length for all four here. Collapsing
compression depends on how many edges merge, and lossless compression on how many
ends land on loops (which allow more sets).

The dissertation concludes from its codes that, without hyperedges, any two
choices of equally many instances give the same length. That holds when all edges
are directed, as in this example, but not in general. An undirected edge has two
ones in its column of the incidence matrix. If both its vertices are in one
instance and it is not part of the instance, it becomes a loop, which has only
**one**. So a choice that turns more undirected edges into loops leaves fewer ones
to send. Experiment 6 joins 10 triangles and 10 paths of 3 vertices in a ring and
compresses it by 10 instances of the path:

| Instances | Edges Left | Ones Left | Non-Collapsing | Lossless |
| --- | --- | --- | --- | --- |
| inside the triangles | 50 | 90 | **595** | **655** |
| the separate paths | 50 | 100 | 639 | 679 |

This does not conflict with [Views](encoding.md#views). That property compares one
graph under two types, and a loop has a single one under every type, as the
hyperedge $\lbrace v \rbrace$ does. Here two different compressed graphs are
compared. Counting a loop as two ones would make the dissertation's statement true
for graphs, but it would break the views, since $\lbrace v \rbrace$ as a
hyperedge has only one.

So the score of a pattern depends on which instances are chosen as well as how
many. [Choosing the Instances](#choosing-the-instances) picks them by that score.

### Other Biases

- **Disjoint instances undercount overlapping patterns** (all modes). Only
  non-overlapping instances can be compressed, so a pattern whose copies overlap
  heavily (a path inside a long chain, a triangle inside a clique, any pattern
  with large automorphism groups in a dense region) is credited with far fewer
  instances than it has. Mining favors patterns whose copies are naturally
  separate.
- **The $\Lambda$ label** (all modes). Unlabeled vertices must be labeled to tell
  the new vertices apart, which costs about one bit per remaining vertex. This
  is nearly the same for every pattern, but it slightly rewards patterns that
  remove more vertices.
- **Lossy scores are not comparable to $L(D)$.** A lossy
  $L(H) + L(D \mid H) < L(D)$ does not mean that $H$ compresses $D$; the
  edgeless pattern above beats $L(D)$ under collapsing compression. Scores from
  different modes are not comparable to each other either.
- **Symmetric patterns pay for distinctions they do not need** (lossless). An
  end names a pattern vertex even when the pattern's symmetry makes several
  choices equivalent (all three vertices of a triangle, say), so symmetric
  patterns pay a little more than they must.

## Choosing a Mode

- **Lossless** is the only mode whose $L(D \mid H)$ is a description length of
  the data, so it is the one that follows the MDL principle. It is the default.
  **Lossless with port labels** is lossless too, but longer, and its length
  depends on how instances are mapped; use it when the compressed graph must
  stand alone, such as for mining it again
  ([Two Lossless Codes](#two-lossless-codes-attachments-and-port-labels)).
- **Non-collapsing** gives a lower bound on the lossless length that is a little
  cheaper to compute and has the biases of [attachments](#lossy-modes-do-not-pay-for-attachments)
  and [vague patterns](#lossy-modes-reward-vague-patterns). It keeps the edge
  structure, so it can serve for quick screening of candidates.
- **Collapsing** follows SUBDUE most closely, for comparisons with it. Its
  biases toward hubs, sparse patterns and the declared type make it a poor
  choice for scoring on its own.

## Finding the Instances

`find_instances` lists every instance of a pattern $H$ in $D$. It lays the vertices of
$H$ over data vertices one at a time, and goes back when none is left to try. Such a
search can waste most of its time in two ways: on vertices that could never fit, and on
finding the same instance again and again.

### Trying Only What Can Fit

After the first vertex, each next one is, where $H$ allows it, joined by an edge to one
that is laid already. The data vertices to try are then the neighbors of those already
used, over edges of the right kind, direction, label and number of ends, that carry the
right vertex label. If the new vertex is joined to several, they must be neighbors of all
of them.

A data vertex $v$ is left out for good as a place for $x$ if it has fewer edges than $x$,
or if $x$ has more different neighbors of some kind than $v$ has. Different vertices of
$H$ need different data vertices, so $v$ could not have room for them all.

The order starts with a vertex whose labels are the rarest in $D$, and goes on with one
that has the most neighbors laid so far.

### Finding Each Instance Once

If $f$ lays $H$ over an instance and $\alpha$ is an automorphism of $H$, then
$f \circ \alpha$ lays $H$ over the same vertices and edges. Without multi-labels, these
are all the ways to do so. A star with 6 equal leaves fits each of its instances in
$6! = 720$ ways, and a search without care finds every one of them.

ITGM keeps the first way: the one for which $(f(0), f(1), \dots)$ comes first in
dictionary order. To find no others, it works out pairs $(x, y)$ of pattern vertices
beforehand, and only lays them so that $f(x) < f(y)$. A partial way that breaks one of
the conditions is dropped at once. (Parallel edges with the same labels are chosen in
increasing order, which settles the edges.) The pairs come from two steps.

1. **Twins.** Two vertices are twins if swapping them, and nothing else, is an
   automorphism. This is an equivalence relation, since
   $(x\ z) = (x\ y)(y\ z)(x\ y)$. For a class $x_1 < x_2 < \dots < x_c$, the pairs are
   $(x_1, x_2), (x_2, x_3), \dots$
2. **The rest.** Let $Q$ be the group of the automorphisms that keep the order inside
   every class of twins. For $x = 0, 1, 2, \dots$, take the members of $Q$ that fix all
   vertices before $x$. For each other vertex $y$ that they can turn $x$ into, $(x, y)$ is
   a pair.

**Theorem (one way is left).** Of all the ways to lay $H$ over the same vertices and
edges, exactly one meets every condition, and it is the first one.

*Proof.* Let $N$ be the group generated by the swaps of twins. It contains every
permutation inside the classes. An automorphism turns twins into twins, so it turns
classes into classes. Following it with a member of $N$ puts the images of each class in
order, which gives a member of $Q$. (Order-keeping maps between classes stay order-keeping
when composed or inverted, so $Q$ is a group.) So every automorphism is $\nu \circ q$ with
$\nu \in N$ and $q \in Q$.

Let $f$ be the first way. Swapping two twins with $f(x) > f(y)$ and $x < y$ would give
an earlier one, so $f$ meets the conditions of step 1. If $q \in Q$ fixes all vertices
before $x$ and turns $x$ into $y$, then $f \circ q$ agrees with $f$ before $x$ and has
$f(y)$ at $x$. It does not come before $f$, so $f(x) < f(y)$, and $f$ meets the conditions
of step 2.

Now let $g$ be any way that meets them all. Then $g = f \circ \nu \circ q$ for some
$\nu \in N$ and $q \in Q$. Since $g$ increases on every class and $q^{-1}$ keeps their
order, $g \circ q^{-1} = f \circ \nu$ increases on every class too. So does $f$, and $\nu$
only moves vertices inside classes, so $\nu$ is the identity and $g = f \circ q$. If $q$
is not the identity, let $x$ be the first vertex that it moves, and $y = q(x)$. The pair
$(x, y)$ gives $f(x) < f(y) = g(x)$. But $q^{-1}$ also fixes all vertices before $x$ and
moves $x$, to $z$ say, so $(x, z)$ is a pair too, and $g(x) < g(z) = f(x)$. This is a
contradiction, so $g = f$. $\blacksquare$

The twins are handled on their own because they are what makes the number of
automorphisms explode in practice, as in stars and cliques, and they are easy to find:
the edges of one twin turn into those of the other. The group $Q$ is that of $H$ with the
twins told apart by an extra label, and comes from the search for the
[canonical form](encoding.md#canonical-forms).

In multi-labeled data, the ways to lay $H$ over the same vertices and edges can leave
different extra labels and differ in length, so all of them are kept and there are no
conditions.

[The benchmarks](../../benchmarks/README.md#finding-instances) show what this saves.

## Choosing the Instances

The instances of a pattern in $D$ often overlap, and compression needs a set
$\mathcal{I}$ that does not. `select_instances` picks one from a list of
instances, such as all of them, which `find_instances` finds.

### What the Best Set Is

Since $L(H)$ does not depend on the choice, the MDL principle asks for the
$\mathcal{I}$ that makes $L(D \mid H)$ shortest, and that is the default. The
dissertation's Section 7.1 instead takes as many instances as possible. The two
often agree, because each instance usually saves bits. But an instance also has
a cost: in lossless mode, each edge end that lands on the new vertex needs an
attachment. An instance at a hub of $D$ can cost more than it saves, and then
adding it makes the description longer.

Leaving an instance out does not ignore part of the data: its vertices and edges
are sent as ordinary ones, at full price, as part of $L(D \mid H)$. It is like a
regression with outliers, in which each point is sent either as a residual or as
its raw value, whichever is shorter. In a lossless mode every choice rebuilds $D$.

The two goals read the pattern differently. For the shortest length, $H$ is a tool
for describing $D$, used only where it helps. For the largest set, $H$ is a
building block of $D$ wherever it fits, so instances that fit badly count against
it, as badly fitted points count against a regression curve. Both are sound rules;
the default follows from looking for what compresses $D$ best.

The largest set is still available, as `objective="size"`: a set with the most
instances and, among those, the shortest $L(D \mid H)$. Use it to follow
Section 7.1.

Experiment 10 compares them on triangles, in graphs with a few hubs and in
graphs with even degrees. Each cell is the number of instances and
$L(D \mid H)$; "in order" takes each triangle that overlaps none taken so far:

| Graph | Vertices | No Instance | In Order | Shortest | Largest Set |
| --- | --- | --- | --- | --- | --- |
| hubs | 100 | 4,138 | 7: 4,080 | **8: 3,925** | 10: 3,939 |
| hubs | 300 | 15,369 | 9: 15,532 | **9: 15,158** | 13: 15,266 |
| hubs | 300 | 15,577 | 16: 15,543 | **18: 15,019** | 23: 15,139 |
| even | 300 | 10,724 | 85: 6,329 | **85: 6,311** | **85: 6,311** |

With even degrees the two goals give the same set. With hubs, the largest set is
longer, and taking triangles in order can be worse than not compressing at all.

### Lengths of Sets of Instances

Trying many sets needs $L(D \mid H)$ quickly. In lossless and non-collapsing
compression, an instance changes the counts that the code's length depends on
(vertices, edges, ones, and labels of each set size), and adds its attachments,
by amounts that do not depend on the other instances chosen. An edge between two
instances has one end at each, and each end is counted with its own instance. So

$$L(D \mid H) = F\Big(c_0 + \sum_{I \in \mathcal{I}} \delta_I\Big) + \sum_{I \in \mathcal{I}} a_I,$$

where $c_0$ holds the counts of $D$, $\delta_I$ is the change made by instance $I$,
$a_I$ is the length of its attachments ($0$ in non-collapsing mode), and $F$ is
the length of the header and graph code for given counts. Each $\delta_I$ and
$a_I$ is computed once. Vertices and edges change equally for every instance; for
simple graphs, only $|\mathcal{I}|$ and the number of loops matter to $F$.

This fails for the other two modes. In collapsing compression, edges from two
instances to the same vertex can merge once both are replaced. With port labels,
an edge between two instances may need a bridge vertex.

### Methods

Finding the best set is a form of set packing, which is NP-hard, so there are
fast methods without a guarantee and an exact one that can take too long:

- **`greedy`** sorts the instances by $L(D \mid H)$ when each is used alone (with
  `objective="size"`, by how many others each overlaps), takes each one that
  overlaps none taken before, and returns the best of the sets it passes
  through, including the empty one.
- **`swaps`** starts from the greedy set and changes it as long as that makes it
  better: it adds an instance, removing up to two that it overlaps and then
  refilling the freed vertices, or drops one.
- **`exact`** returns a best set. It goes through the vertices of $D$ one at a
  time and decides which instance, if any, covers each. Partial choices that use
  the same later vertices and have the same counts can be finished in the same
  ways, so only the cheapest is kept. Partial choices whose best possible
  finish is no better than the set found by `swaps` are dropped. When the search
  exceeds its `limit` on steps it raises an error instead of returning a set that
  may not be the best.
- **`auto`**, the default, runs `swaps` for at most 5,000,000 steps, then tries
  `exact` with a small limit and returns the `swaps` set if that is not enough.
  The result's `optimal` says which happened. Only patterns with thousands of
  heavily overlapping instances reach the limit on `swaps`, and most of the
  improvement comes long before it.

Limits count steps, not seconds, and ties are broken by vertex numbers, so the
same input always gives the same set. How far `exact` reaches depends on how much
the instances overlap rather than on their number. In experiment 10 it solves
every graph in a fraction of a second, but patterns like short paths, which have
many overlapping instances at every vertex, are out of its reach beyond small
graphs. The three methods there:

| Graph | Vertices | Triangles | Greedy | Swaps | Exact |
| --- | --- | --- | --- | --- | --- |
| hubs | 300 | 130 | 9: 15,158 | 9: 15,158 | 9: 15,158 |
| even | 100 | 72 | 29: 1,726 | 29: 1,724 | 30: 1,687 |
| even | 300 | 216 | 80: 6,552 | 84: 6,361 | 85: 6,311 |
| even | 300 | 226 | 82: 6,424 | 86: 6,236 | 87: 6,185 |

For collapsing compression and port labels, `greedy` and `swaps` search with the
lengths of non-collapsing and lossless compression and then compare the sets they
found (and the empty one) by their real lengths. `exact` measures every
non-overlapping set, which is practical for about 20 instances.

Instances with the same vertices and edges, such as the six ways to lay a
triangle over itself, count as one: the one that gives the shortest length when
used alone is kept.

## Collections of Graphs

The data can also be a **collection**: a list of $N$ graphs $G_1, \ldots, G_N$,
such as the molecules of a dataset, instead of one graph. The pattern is sent
once, and every graph can then be compressed by its own instances of it. An
instance lies inside one graph. A collection of one graph is compressed exactly as
that graph alone, so nothing above changes.

Both sides agree on $N$ beforehand, as they do on the type and the alphabets. The
codeword is then, in order,

1. the [collection header](#the-collection-header), in the lossless modes;
2. the [list of compressed graphs](#listing-the-compressed-graphs);
3. the codeword of each graph: that of the compressed graph for those on the list,
   and the ordinary graph code for the others.

### One Type for Every Graph

The graphs do not have to be of the same type. All of them are encoded as the
**most specific graph type that every graph in the collection can be expressed
as**, the collection's minimal type. It has a feature exactly if some graph needs
it: if one graph has a loop and another has parallel edges, all are encoded as
multigraphs with loops, and if some have only directed and others only undirected
edges, all are encoded as mixed graphs. The alphabets are shared in the same way.

One type means one code, so the receiver needs no type for each graph, and the
pattern is sent once, in the code of all of them. A graph pays little for features
that only others have ([Views](encoding.md#views)): nothing for loops, parallel edges
and hyperedges, 1 or 2 bits for the kind of edge that it lacks in a mixed collection,
and 1 bit for each multi-labeled part in which it has at most one label per element.

One case has no such type: a part (the vertices, the undirected edges or the
directed edges) that is labeled in some graphs and unlabeled in others. An unlabeled
vertex viewed as a labeled one gets the label $0$, which could not be told from the
label $0$ of the other graphs. ITGM refuses such a collection. A graph without edges
of a kind does not count as unlabeled there, and a graph without any edges fits every
directedness.

A more general type can be declared, as for one graph.

### Listing the Compressed Graphs

Most patterns occur in only some of the graphs. A graph without the pattern can
still be sent with the code of compressed graphs, compressed by no instance, but
that code has room for the new label $\Lambda$ and for what the mode adds, and the
graph pays for that room without using it. With 4 vertex labels, a label takes 2
bits; $\Lambda$ makes 5 labels, and every label takes 3. A graph that holds the
pattern can also be one that it does not make shorter.

So each graph is sent in whichever way is shorter, and the receiver has to be told
which way that is. ITGM sends a **list of the compressed graphs**: how many there
are, $m$, and then which $m$ of the $N$ they are, as a
[subset](encoding.md#subsets):

$$\lceil \lg (N + 1) \rceil + \left\lceil \lg \binom{N}{m} \right\rceil \text{ bits.}$$

There are two simpler ways. One can compress **every** graph, which needs no
signal, or send a **flag** of one bit for each graph. Signaling which graphs are
compressed with a list gives the smallest number of bits most of the time, and is
never far from it, whatever share of the graphs has the pattern:

- *Against compressing every graph, it loses at most
  $\lceil \lg (N + 1) \rceil$ bits*: 10 bits for 1,000 graphs, in total. The list
  may name all $N$ graphs, and then $\binom{N}{N} = 1$, so the subset is free and
  only the count remains.
- *Against flags, it loses at most $\lceil \lg (N + 1) \rceil$ bits*, because
  $\binom{N}{m} \le 2^N$, so the subset never takes more than $N$ bits. Usually it
  takes far fewer: naming 50 of 1,000 graphs takes 283 bits instead of 1,000. In
  the worst case, when half of the graphs are compressed, the subset saves about
  $\tfrac{1}{2} \lg N$ bits itself and the list loses only about as much.

What it can win has no such limit. Compressing every graph wastes bits in each
graph without the pattern, and flags spend a bit on each graph, so both losses grow
with $N$.

Both bounds are cases of one. Suppose the two sides assume that a share $p$ of the
graphs is compressed, and spend $-\lg p$ bits on each compressed graph and
$-\lg (1 - p)$ on each other one, which is the best code for that share. Compressing
every graph is $p = 1$, and flags are $p = \tfrac{1}{2}$. For $m$ compressed graphs
this code takes $-\lg \left( p^m (1 - p)^{N - m} \right)$ bits. By the binomial
theorem $\binom{N}{m} p^m (1 - p)^{N - m} \le 1$, so

$$\lg \binom{N}{m} \le -\lg \left( p^m (1 - p)^{N - m} \right).$$

The list is therefore at most $\lg (N + 1)$ bits longer (before rounding up) than
the code for *any* share $p$, even the one that fits the data best. Sending the
count is the price of not knowing the share in advance. $\blacksquare$

The list does not win every time. When nearly every graph is compressed, or when
compressing a graph without the pattern costs nothing, compressing every graph is
shorter by the count. In small collections, flags can be shorter by a few bits.
ITGM always uses the list, because choosing among the three would itself have to be
signaled, and there is almost nothing left to gain.

Experiment 11 of [`compression-experiments.py`](compression-experiments.py)
measures this on collections of 1,000 random trees with 14 to 22 vertices, of which
a share grows from a ring of six vertices, which is the pattern. The cells are the
bits saved, $L(D) - L(H) - L(D \mid H)$:

| Vertex Labels | Graphs with the Ring | Every Graph Compressed | Flags | List |
| --- | --- | --- | --- | --- |
| 4 | 1% | −17,475 | −561 | **351** |
| 4 | 2% | −16,788 | −55 | **797** |
| 4 | 5% | −14,746 | 1,456 | **2,163** |
| 4 | 10% | −11,318 | 3,943 | **4,468** |
| 4 | 25% | −1,182 | 11,351 | **11,534** |
| 4 | 50% | 15,963 | **23,964** | 23,959 |
| 4 | 100% | **49,954** | 48,954 | 49,944 |
| 5 | 1% | **623** | −377 | 613 |
| 5 | 10% | **6,663** | 5,663 | 6,653 |
| 5 | 100% | **67,786** | 66,786 | 67,776 |

With 4 vertex labels, a graph without the ring costs 18 more bits compressed than
not, one for each vertex. If every graph is compressed, a ring in a quarter of the
graphs looks like no pattern at all, and flags still hide one in 2% of them. With 5
labels, $\Lambda$ is a sixth label and labels keep their 3 bits, so compressing every
graph is free and beats the list by the 10 bits of the count. Nowhere is the list
more than 10 bits from the best, and it is the only one of the three that is never
far from it.

### Choosing the Graphs

The length of the list depends only on how many graphs are on it. So for each $m$
the best choice is the $m$ graphs that compression shortens most, and trying every
$m$ from $0$ to $N$, after sorting the graphs once, gives the best list. The
instances are [chosen](#choosing-the-instances) in each graph by itself first. If
those are the best in each graph, the result is the shortest $L(D \mid H)$ there is,
and `optimal` says so.

A graph can be on the list although compression makes it a little longer, if a
larger $m$ makes the list shorter; it can even be there without an instance, when
nearly all other graphs are. And a graph with instances is left off when compressing it
saves less than its place on the list costs. With `objective="size"`, every graph
with an instance is compressed.

For example, take four graphs with 6 to 8 vertices and 4 vertex labels. The first and
third hold a ring of five:

| Graph | As It Is | Compressed |
| --- | --- | --- |
| 1 | 89 | **40** |
| 2 | **83** | 91 |
| 3 | 75 | **28** |
| 4 | **52** | 58 |

As they are, the four take $L(D) = 299$ bits. The list says that $m = 2$ graphs are
compressed, in $\lceil \lg 5 \rceil = 3$ bits, and which 2 of the 4, in
$\lceil \lg 6 \rceil = 3$ bits. So
$L(D \mid H) = 6 + 40 + 83 + 28 + 52 = 209$, and with $L(H) = 47$ the total is 256.
Compressing every graph gives $L(D \mid H) = 217$. Flags give 207 here, because
4 graphs are so few.

### The Collection Header

The score of one graph does not favor a pattern because of the type the data is
declared to have, since every codeword starts with the
[header](#why-the-header-is-needed) that says what the graph really uses. In a
collection, the compressed graphs have that header and the others do not. A declared
type that is too general would then add different numbers of bits to the two, and
could change which graphs are worth compressing, and so which pattern is best.

So in the lossless modes a collection starts with a header of its own, which says
which features of the declared type any of its graphs uses:

| Question | Sent When the Type Is or Allows | Bits |
| --- | --- | --- |
| Are the edges undirected, directed or both? | mixed | 2 |
| Does any graph have loops? | loops | 1 |
| Does any have hyperedges? | hyperedges | 1 |
| Does any have parallel edges? | parallel edges | 1 |
| Does any vertex, undirected edge or directed edge have more than one label? | multi-labeled, for each part | 1 each |

Everything after it is encoded as the type it describes, which is the minimal type of
the collection. The pattern comes before the header and is sent with the declared
type. For any two types that the collection belongs to, $L(H) + L(D \mid H)$ then
differs by the same number of bits for every pattern, and the same graphs and
instances are chosen. The tests check this on random collections, under the same two
conditions as for one graph.

The uncompressed collection is given the same header, so $L(D)$ includes it. What the
header saves is not the pattern's doing, and must not count for it. The lossy modes
have no header, as for one graph.

# Graph Types

This page defines the kinds of graphs that the codes describe: graphs,
self-loops, multigraphs, directed and mixed graphs, hypergraphs, and labeled and
multi-labeled graphs. It ends with the example graphs used throughout the
documentation.

## Graphs

A **graph** $G = (V, E)$ is a finite, non-empty set $V$ of **vertices** and a set
$E$ of **edges**, where each edge is a set of two distinct vertices,

$$E \subseteq \lbrace \lbrace u, v \rbrace : u, v \in V,\ u \neq v \rbrace.$$

The vertices $u$ and $v$ of an edge $e = \lbrace u, v \rbrace$ are its
**endpoints**. They are **adjacent** to each other, and each is **incident** to
$e$. The **degree** of a vertex is the number of edges incident to it. A graph
with these restrictions, with no self-loops, no parallel edges and no labels, is
called a **simple graph**.

## Self-Loops

A **self-loop** (or **loop**) is an edge that joins a vertex to itself. As a set,
the loop at $v$ is the one-vertex edge $\lbrace v \rbrace$. A graph that allows
loops has

$$E \subseteq \lbrace e \subseteq V : 1 \le \lvert e \rvert \le 2 \rbrace.$$

## Multigraphs

Two edges are **parallel** (or **multiple edges**) when they have the same
endpoints. A **multigraph** allows parallel edges, so its edges form a
**multiset**: the same edge may occur more than once. A graph without parallel
edges is sometimes called **single-edged**.

## Directed Graphs

A **directed graph** (or **digraph**) $D = (V, A)$ has a set $A$ of **directed
edges** (or **arcs**), where each arc is an ordered pair $(u, v)$ of vertices.
The arc $(u, v)$ goes from its **tail** $u$ to its **head** $v$. A **directed
loop** is an arc $(v, v)$. Two arcs are parallel when they have the same tail and
the same head; the arcs $(u, v)$ and $(v, u)$ are not parallel. A **directed
multigraph** allows parallel arcs.

A graph whose edges have no direction, as in the previous sections, is called
**undirected** when the distinction matters.

## Mixed Graphs

A **mixed graph** $M = (V, E, A)$ has both undirected edges $E$ and directed
edges $A$ on the same vertex set. Undirected and directed graphs are the mixed
graphs with $A = \emptyset$ and $E = \emptyset$, respectively.

## Hypergraphs

A **hypergraph** $H = (V, E)$ lets an edge join any non-empty set of vertices:

$$E \subseteq \lbrace e \subseteq V : e \neq \emptyset \rbrace.$$

Its edges are called **hyperedges**. A hyperedge with one vertex is a loop, and a
hypergraph whose edges all have at most two vertices is an ordinary graph with
loops. A **multi-hypergraph** allows the same hyperedge more than once.

A **directed hypergraph** has **directed hyperedges** (or **hyperarcs**)
$(T, H)$, where the tail $T$ and the head $H$ are non-empty sets of vertices.
A directed graph is the case $\lvert T \rvert = \lvert H \rvert = 1$. Here the
tail and head may share vertices, and a directed hyperedge with
$T \cap H \neq \emptyset$ is called a directed loop.

## Labeled Graphs

A **labeled graph** attaches a label to every vertex and every edge. Labels come
from finite **alphabets**: $\Sigma_V$ for vertices, $\Sigma_E$ for undirected
edges and $\Sigma_A$ for directed edges. **Labeling functions** assign them:

$$\varphi_V : V \to \Sigma_V, \qquad \varphi_E : E \to \Sigma_E, \qquad \varphi_A : A \to \Sigma_A.$$

A graph may label some parts and not others, such as labeled vertices with
unlabeled edges. An unlabeled part behaves like a part in which every element has
the same label, from an alphabet with one label.

## Multi-Labeled Graphs

A **multi-labeled graph** attaches a non-empty set of labels to every vertex and
edge:

$$\varphi_V : V \to 2^{\Sigma_V} \setminus \lbrace \emptyset \rbrace,$$

and likewise for $\varphi_E$ and $\varphi_A$. A labeled graph is the case in which
every set has one label.

## Isomorphism

Two graphs are **isomorphic** when one can be turned into the other by renaming
its vertices (and, in a multigraph, matching up its edges) so that every edge,
its direction and every label are kept. An isomorphism from a graph to itself is
an **automorphism**. Isomorphic graphs are the same graph drawn or numbered
differently, so a code for graphs must give them the same codeword. A
**canonical form** picks one numbering for every set of isomorphic graphs; see
[How Graphs Are Encoded](encoding.md#canonical-forms).

## Combining the Properties

The properties above are independent, and their names combine. A *labeled mixed
multigraph*, for example, has undirected and directed edges, may have parallel
edges, and has one label on every vertex and edge.

Combining all of them gives the most general type: the **multi-labeled mixed
multi-hypergraph with loops**,

$$G = (V, E, A, \varphi_V, \varphi_E, \varphi_A),$$

where $E$ is a multiset of non-empty subsets of $V$, $A$ is a multiset of pairs
$(T, H)$ of non-empty subsets of $V$, and each $\varphi$ maps to non-empty sets of
labels. Every other type is a restriction of it.

The types are ordered by restriction: a graph of one type is also a graph of
every more general type, so it can be **viewed** as any of them. A graph's
**minimal type** is the most restrictive type it belongs to: it is directed only
if it has no undirected edges, a multigraph only if it has parallel edges, and so
on for each property.

The graphs of a **collection** do not need to be of the same type. The collection's
minimal type is the most restrictive type that every graph in it can be viewed as,
and all of them are encoded as that type
([Collections of Graphs](compression.md#one-type-for-every-graph)).

## Example Graphs

These graphs are the running examples for the documentation.
[How Graphs Are Encoded](encoding.md#codewords-of-the-example-graphs) gives each
one's codeword. Each is named by a short identifier, such as `graph`, and its
vertices are numbered $0, 1, 2, \ldots$ in the order they are listed when the
graph is encoded.

### `graph`: A Simple Graph

$V = \lbrace a, b, c, d, e, f \rbrace$ and
$E = \lbrace ab, bc, bd, cd, ef \rbrace$, writing $uv$ for the edge
$\lbrace u, v \rbrace$. Vertex $a$ is adjacent to $b$ but not to $c$, and the
degrees of $a$, $b$ and $c$ are $1$, $3$ and $2$. The graph has two pieces: the
triangle $b, c, d$ with $a$ attached, and the edge $ef$.

![The simple graph graph](../examples/graph/graph.svg)

### `directed-graph`: A Directed Graph

$V = \lbrace a, b, c, d, e, f \rbrace$ and
$A = \lbrace (b, a), (b, c), (c, d), (d, b), (e, f), (f, e) \rbrace$. The arcs
$(b, c)$, $(c, d)$ and $(d, b)$ form a directed cycle, and $(e, f)$ and
$(f, e)$ join the same vertices in opposite directions, so they are not
parallel.

![The directed graph directed-graph](../examples/directed-graph/directed-graph.svg)

### `mixed-graph`: A Mixed Graph

$V = \lbrace a, b, c, d, e, f \rbrace$ with undirected edges
$E = \lbrace \lbrace a, b \rbrace, \lbrace b, c \rbrace, \lbrace c, d \rbrace \rbrace$
and directed edges
$A = \lbrace (a, b), (b, a), (c, b), (d, b), (e, f), (f, e) \rbrace$. The
vertices $a$ and $b$ are joined by an undirected edge and by an arc each way;
$e$ and $f$ are joined only by arcs.

![The mixed graph mixed-graph](../examples/mixed-graph/mixed-graph.svg)

### `hypergraph-encoding`: A Hypergraph with a Loop

$V = \lbrace a, b, c, d, e, f \rbrace$ and
$E = \lbrace \lbrace a, c \rbrace, \lbrace a, c, e \rbrace, \lbrace b \rbrace, \lbrace c, d, f \rbrace \rbrace$.
Two hyperedges have three vertices, and $\lbrace b \rbrace$ is a loop.

![The hypergraph hypergraph-encoding](../examples/hypergraph-encoding/hypergraph-encoding.svg)

### `multigraph`: A Directed Multigraph

$V = \lbrace w, x, y, z \rbrace$ and the multiset of arcs
$A = \lbrace (w, x), (w, x), (x, y), (x, z), (y, w), (z, x), (z, y) \rbrace$.
The two arcs $(w, x)$ are parallel; $(x, z)$ and $(z, x)$ are not.

![The directed multigraph multigraph](../examples/multigraph/multigraph.svg)

### `graph-labeling`: A Labeled Graph

The Petersen graph on $V = \lbrace a, b, \ldots, j \rbrace$, with
$E = \lbrace ab, ae, af, bc, bg, cd, ch, de, di, ej, fh, fi, gi, gj, hj \rbrace$,
$\Sigma_V = \lbrace \alpha, \beta, \gamma \rbrace$ and
$\Sigma_E = \lbrace \zeta, \xi, \rho, \tau, \omega \rbrace$. The vertex labeling
$\varphi_V$ maps

$$a, d, g, h \mapsto \alpha, \qquad c, i, j \mapsto \beta, \qquad b, e, f \mapsto \gamma,$$

and the edge labeling $\varphi_E$ maps

$$ae, bc, di, fh \mapsto \zeta, \qquad af, bg, cd, ej \mapsto \xi, \qquad gi, hj \mapsto \tau, \qquad ab, ch, de, fi, gj \mapsto \omega.$$

No edge is labeled $\rho$: an alphabet may hold labels that the graph does not
use. The figure shows each vertex's label, with its name beside it.

![The labeled graph graph-labeling](../examples/graph-labeling/graph-labeling.svg)

### `multigraph-labeling`: A Labeled Multigraph

The multigraph on $V = \lbrace w, x, y, z \rbrace$ with edges
$e_1, \ldots, e_7$ joining $wx$, $wx$, $wy$, $xy$, $xz$, $xz$ and $yz$, the
undirected multigraph underlying `multigraph`. It has the same alphabets as
`graph-labeling`, with

$$w, z \mapsto \alpha, \qquad x \mapsto \beta, \qquad y \mapsto \gamma,$$

$$e_1, e_7 \mapsto \zeta, \qquad e_3, e_6 \mapsto \xi, \qquad e_2 \mapsto \rho, \qquad e_5 \mapsto \tau, \qquad e_4 \mapsto \omega.$$

Each pair of parallel edges has two different labels.

![The labeled multigraph multigraph-labeling](../examples/multigraph-labeling/multigraph-labeling.svg)

### `toy-labeled-graph`: A Labeled Graph of People

The dissertation's toy example. Eight people, Paul, James, Mary, David, Lisa, Amy,
Brian and John, are vertices $0, \ldots, 7$ labeled Person. An undirected edge
labeled Friend joins each pair of friends. With one label on each vertex, a person's
age, gender and income have to be vertices of their own, joined to the person by
edges labeled Age, Gender and Income. So there are $8 + 24 = 32$ vertices and
$12 + 24 = 36$ edges, with

$$\Sigma_V = \lbrace \text{Person}, \text{20s}, \text{30s}, \text{Male}, \text{Female}, \text{Low}, \text{Medium}, \text{High} \rbrace, \qquad \Sigma_E = \lbrace \text{Friend}, \text{Age}, \text{Gender}, \text{Income} \rbrace.$$

![The labeled graph toy-labeled-graph](../examples/toy-labeled-graph/toy-labeled-graph.svg)

### `toy-multi-labeled-graph-pattern`: A Multi-Labeled Graph

The same eight people as in `toy-labeled-graph`, in the same order, with an
undirected edge labeled Friend between each pair of friends. Each person's label set holds four labels, one for each attribute: their name,
gender, age group and income, so

$$\Sigma_V = \lbrace \text{Name: Paul}, \ldots, \text{Name: John}, \text{Gender: Male}, \text{Gender: Female}, \text{Age: 20s}, \text{Age: 30s}, \text{Income: Low}, \text{Income: Medium}, \text{Income: High} \rbrace$$

has $15$ labels, and $\Sigma_E = \lbrace \text{Friend} \rbrace$ has one.

![The multi-labeled graph toy-multi-labeled-graph-pattern](../examples/toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.svg)

### `molecules`: A Collection of Graphs

Six small molecules, each a graph of its own: the amino acids glycine, alanine, serine and
cysteine, and then ethanol and urea. The vertices are the atoms other than hydrogen, labeled
with their elements, and the edges are the bonds, so

$$\Sigma_V = \lbrace \text{C}, \text{O}, \text{N}, \text{S} \rbrace, \qquad \Sigma_E = \lbrace \text{single}, \text{double} \rbrace.$$

A double line is a double bond. The part that the amino acids share is shaded.

![The collection molecules](../examples/molecules/molecules.svg)

# Graph Types

This page defines the kinds of graphs that ITGM works with: graphs, self-loops,
multigraphs, directed and mixed graphs, hypergraphs, and labeled and
multi-labeled graphs. It ends with how ITGM describes these types and with the
example graphs used throughout the documentation.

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
A directed graph is the case $\lvert T \rvert = \lvert H \rvert = 1$. ITGM lets
the tail and head share vertices, and calls a directed hyperedge with
$T \cap H \neq \emptyset$ a directed loop.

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

## Graph Types in ITGM

ITGM stores every graph as the general type above, with vertices numbered
$0, 1, \ldots, n - 1$ for $n \ge 1$ and labels numbered $0, 1, \ldots,
\lvert \Sigma \rvert - 1$. A `GraphType` names a restriction with seven flags:

| Flag | Values | Restricts |
| --- | --- | --- |
| `directedness` | undirected, directed, mixed | which kinds of edges are allowed |
| `hyper` | `False`, `True` | edges with more than two vertices, and directed edges with more than one tail or head vertex |
| `multi` | `False`, `True` | parallel edges (labels are ignored when comparing edges) |
| `loops` | `False`, `True` | self-loops |
| `vertex_labeling` | none, single, multi | the labels on each vertex |
| `undirected_labeling` | none, single, multi | the labels on each undirected edge |
| `directed_labeling` | none, single, multi | the labels on each directed edge |

A graph's **minimal type** is the most restrictive type it fits. A graph of one
type can be viewed as any more general type; an unlabeled part then gets one
label, $0$, on every element.

## Example Graphs

These graphs are the running examples for the documentation. Vertices
$a, b, c, \ldots$ are numbered $0, 1, 2, \ldots$, and each graph's file in
[`examples/`](examples/) is shown in ITGM's `.itgm` format, described in the
[README](../README.md#files-and-converters). Labeled examples also have a
`.labels` file that names their labels.

### Path: A Simple Graph

The path $a - b - c - d$: $V = \lbrace a, b, c, d \rbrace$ and
$E = \lbrace \lbrace a, b \rbrace, \lbrace b, c \rbrace, \lbrace c, d \rbrace \rbrace$.
File: `path.itgm`.

```mermaid
graph LR
	a --- b --- c --- d
```

<!-- example: path -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
u 0 1
u 1 2
u 2 3
```

### Directed: A Directed Graph

$A = \lbrace (a, d), (c, a), (d, b) \rbrace$ on the same four vertices. File:
`directed.itgm`.

```mermaid
graph LR
	a --> d
	c --> a
	d --> b
```

<!-- example: directed -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
d 0 -> 3
d 2 -> 0
d 3 -> 1
```

### Mixed: A Mixed Graph

The undirected edges of the path and the arcs of the directed graph together.
File: `mixed.itgm`.

```mermaid
graph LR
	a --- b --- c --- d
	a --> d
	c --> a
	d --> b
```

<!-- example: mixed -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
u 0 1
u 1 2
u 2 3
d 0 -> 3
d 2 -> 0
d 3 -> 1
```

### Hypergraph: A Hypergraph with a Loop

$V = \lbrace a, b, c, d, e, f \rbrace$ and
$E = \lbrace \lbrace a, c \rbrace, \lbrace a, c, e \rbrace, \lbrace b \rbrace, \lbrace c, d, f \rbrace \rbrace$.
Two hyperedges have three vertices, and $\lbrace b \rbrace$ is a loop. File:
`hypergraph.itgm`.

<!-- example: hypergraph -->
```text
itgm graph 1
alphabets 0 0 0
graph 6
u 0 2
u 0 2 4
u 1
u 2 3 5
```

### Multigraph: A Multigraph

The path with a second edge $\lbrace a, b \rbrace$, parallel to the first. File:
`multigraph.itgm`.

```mermaid
graph LR
	a --- b
	a --- b
	b --- c --- d
```

<!-- example: multigraph -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
u 0 1
u 0 1
u 1 2
u 2 3
```

### Labeled Path: A Labeled Graph

The path with $\Sigma_V = \lbrace A, B \rbrace$ and $\Sigma_E = \lbrace x, y \rbrace$:
$\varphi_V$ maps $a, b, c, d$ to $A, B, A, B$, and $\varphi_E$ maps
$\lbrace a, b \rbrace, \lbrace b, c \rbrace, \lbrace c, d \rbrace$ to $x, y, x$.
File: `labeled-path.itgm`.

```mermaid
graph LR
	a["a: A"] ---|x| b["b: B"] ---|y| c["c: A"] ---|x| d["d: B"]
```

<!-- example: labeled-path -->
```text
itgm graph 1
alphabets 2 2 0
graph 4
v 0 0
v 1 1
v 2 0
v 3 1
u 0 1 : 0
u 1 2 : 1
u 2 3 : 0
```

### Labeled Mixed: A Labeled Mixed Graph

The labeled path plus the arcs of the directed graph, with
$\Sigma_A = \lbrace z \rbrace$, so every arc is labeled $z$. File:
`labeled-mixed.itgm`.

```mermaid
graph LR
	a["a: A"] ---|x| b["b: B"] ---|y| c["c: A"] ---|x| d["d: B"]
	a -->|z| d
	c -->|z| a
	d -->|z| b
```

<!-- example: labeled-mixed -->
```text
itgm graph 1
alphabets 2 2 1
graph 4
v 0 0
v 1 1
v 2 0
v 3 1
u 0 1 : 0
u 1 2 : 1
u 2 3 : 0
d 0 -> 3 : 0
d 2 -> 0 : 0
d 3 -> 1 : 0
```

### Multi-Labeled Path: A Multi-Labeled Graph

The path with $\Sigma_V = \lbrace A, B \rbrace$ and vertex label sets
$\varphi_V(a) = \lbrace A \rbrace$, $\varphi_V(b) = \lbrace A, B \rbrace$,
$\varphi_V(c) = \lbrace B \rbrace$ and $\varphi_V(d) = \lbrace A \rbrace$. Its
edges are unlabeled. File: `multi-labeled-path.itgm`.

```mermaid
graph LR
	a["a: {A}"] --- b["b: {A, B}"] --- c["c: {B}"] --- d["d: {A}"]
```

<!-- example: multi-labeled-path -->
```text
itgm graph 1
alphabets 2 0 0
graph 4
v 0 0
v 1 0 1
v 2 1
v 3 0
u 0 1
u 1 2
u 2 3
```

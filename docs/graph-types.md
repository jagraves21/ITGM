# Graph types

ITGM works with one general kind of graph, the **multi-labeled mixed
multi-hypergraph with loops**. Every other graph type, from a simple graph up,
is a restriction of it described by seven independent flags. This page defines
the general graph, the flags, and the example graphs that the other documents
use.

## The general graph

A graph has:

- **Vertices** `0, 1, …, n − 1`, with `n ≥ 1`.
- **Undirected edges.** Each one joins a non-empty set of vertices.
- **Directed edges.** Each one goes from a non-empty *tail* set of vertices to a
  non-empty *head* set. The two sets may share vertices.
- **Labels.** Vertices, undirected edges and directed edges each draw labels from
  their own alphabet, `0 … s − 1`, where `s` is that alphabet's size. Every
  vertex and edge carries a set of labels, which may be empty. Label names, such
  as `C` or `H`, live outside the graph in a label map.

The edges form a list, so the same edge may appear more than once. An edge's
position in the list carries no meaning: two graphs that differ only in how their
vertices are numbered and their edges are listed are **isomorphic**, and ITGM
treats them as the same graph.

## The seven flags

A graph type sets each of these flags. A graph has a type when every vertex and
edge fits every flag.

| Flag | Values | A graph fits when |
| --- | --- | --- |
| directedness | undirected, directed, mixed | it has only undirected edges, only directed edges, or either |
| hyper | no, yes | with *no*: every undirected edge has at most 2 vertices, and every directed edge has 1 tail and 1 head vertex |
| multi | no, yes | with *no*: no two edges are parallel. Edges are **parallel** when they are both undirected on the same vertex set, or both directed with the same tail and the same head. Labels are ignored. |
| loops | no, yes | with *no*: it has no loops. A **loop** is an undirected edge on one vertex, or a directed edge whose tail and head share a vertex. |
| vertex labeling | none, single, multi | every vertex has no labels, exactly one label, or a non-empty set of labels |
| undirected edge labeling | none, single, multi | the same, for undirected edges |
| directed edge labeling | none, single, multi | the same, for directed edges |

Each flag's values are ordered from most to least restrictive: undirected and
directed both come before mixed; *no* comes before *yes*; and none comes before
single, which comes before multi. A type `t1` is **at most** a type `t2`
(`t1 ≤ t2`) when every flag of `t1` is at most the same flag of `t2`. Then every
graph of type `t1` is also a graph of type `t2`, after one adjustment: a part
that `t1` leaves unlabeled but `t2` labels gets the label `0`, from an alphabet
of one label, on every element.

The **minimal type** of a graph is the most restrictive type it fits. A graph
with no edges reports the undirected directedness.

Common names for types:

| Name | Flags that differ from the simple graph |
| --- | --- |
| simple graph | none: undirected, not hyper, not multi, no loops, unlabeled |
| directed graph | directed |
| mixed graph | mixed |
| hypergraph | hyper |
| multigraph | multi |
| labeled graph | single labeling on some parts |
| multi-labeled graph | multi labeling on some parts |
| general graph | mixed, hyper, multi, loops, multi labeling on every part |

Names combine: a *labeled mixed multigraph* is mixed and multi, with single
labeling.

## Example graphs

These graphs are the running examples. Their files are in
[`examples/`](examples/), and the [encoding](encoding.md) document gives each
one's codeword. Vertices `a, b, c, …` are `0, 1, 2, …` in the files. Labeled
examples have a `.labels` file that names their labels.

### `path`: a simple graph

The path a – b – c – d.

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

### `directed`: a directed graph

Three directed edges: a → d, c → a and d → b.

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

### `mixed`: a mixed graph

The edges of `path` and `directed` together.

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

### `hypergraph`: a hypergraph with a loop

Six vertices and four undirected edges: {a, c}, {a, c, e}, {b} and {c, d, f}.
Two edges have three vertices, so the graph is hyper. The edge {b} has one
vertex, so it is a loop.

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

### `multigraph`: a multigraph

The path a – b – c – d with a second, parallel edge between a and b.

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

### `labeled-path`: a labeled graph

The path with vertex labels A, B, A, B and edge labels x, y, x. The vertex and
undirected edge alphabets each have two labels.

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

### `labeled-mixed`: a labeled mixed graph

`labeled-path` plus the directed edges of `directed`, each labeled z. The
directed edge alphabet has the one label z.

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

### `multi-labeled-path`: a multi-labeled graph

The path with vertex label sets {A}, {A, B}, {B} and {A}, and unlabeled edges.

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

## The file format

In an `.itgm` file, `alphabets` gives the vertex, undirected edge and directed
edge alphabet sizes, and `graph n` starts a graph on `n` vertices. Then:

- `v <i> <labels…>` gives vertex `i`'s labels (a vertex with no line has none);
- `u <vertices…> [: <labels…>]` is an undirected edge;
- `d <tail…> -> <head…> [: <labels…>]` is a directed edge, such as
  `d 0 1 -> 2 : 5` from {0, 1} to {2} with label 5.

A file starting with `itgm dataset 1` holds several `graph` blocks. The
[README](../README.md#files-and-converters) lists the other formats ITGM reads
and writes.

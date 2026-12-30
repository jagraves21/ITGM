# How Graphs Are Encoded

This page defines the **incidence-matrix code**, a prefix-free binary code for
every [graph type](graph-types.md). A graph's codeword is built from a few
counts, its incidence matrices and its labels, using standard codes for integers
and subsets.

## Notation

Logarithms are base 2, written $\lg x = \log_2 x$. A graph has vertices $V$,
undirected edges $E$, directed edges $A$, and label alphabets $\Sigma_V$,
$\Sigma_E$ and $\Sigma_A$, as in [Graph Types](graph-types.md). Codewords are
concatenated left to right, and $\epsilon$ is the empty codeword.

Before any codeword is sent, the sender and the receiver agree on:

- the graph type;
- the alphabet sizes $\lvert \Sigma_V \rvert$, $\lvert \Sigma_E \rvert$ and
  $\lvert \Sigma_A \rvert$;
- an integer code $\iota$, a count function $c$ and a canonical form, all defined
  below.

## Codes for Integers

Integers with no upper bound known in advance, such as the numbers of vertices
and edges, are sent with a universal code for the positive integers. Three are
used, all from P. Elias,
["Universal codeword sets and representations of the integers"](https://doi.org/10.1109/TIT.1975.1055349),
*IEEE Transactions on Information Theory* 21(2), 1975. The paper is behind the IEEE
paywall; the Wikipedia articles linked in the table describe each code in full:

| Code | Length $L(n)$ in Bits | Construction |
| --- | --- | --- |
| Elias $\delta$ | $\lfloor \lg n \rfloor + 2 \lfloor \lg(\lfloor \lg n \rfloor + 1) \rfloor + 1$ | [Elias delta coding](https://en.wikipedia.org/wiki/Elias_delta_coding) |
| Elias $\gamma$ | $2 \lfloor \lg n \rfloor + 1$ | [Elias gamma coding](https://en.wikipedia.org/wiki/Elias_gamma_coding) |
| Elias $\omega$ | $L(1) = 1$ and $L(n) = \lfloor \lg n \rfloor + 1 + L(\lfloor \lg n \rfloor)$ | [Elias omega coding](https://en.wikipedia.org/wiki/Elias_omega_coding) |

Below, $\iota$ stands for whichever of the three is chosen, and $L_\iota(n)$ for
its length. Lengths in bits for some values of $n$:

| $n$ | $1$ | $2$ | $4$ | $16$ | $32$ | $100$ | $10^3$ | $10^6$ | $10^9$ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| $\gamma$ | 1 | 3 | 5 | 9 | 11 | 13 | 19 | 39 | 59 |
| $\delta$ | 1 | 4 | 5 | 9 | 10 | 11 | 16 | 28 | 38 |
| $\omega$ | 1 | 3 | 6 | 11 | 12 | 13 | 17 | 31 | 41 |

**Why $\delta$ is the default.** An ideal code for integers spends about $\lg n$
bits on $n$. $\gamma$ spends about $2 \lg n$, so it doubles the cost of every count
in a large graph. $\delta$ spends about $\lg n + 2 \lg \lg n$, which is close to
ideal. It is never more than one bit longer than $\gamma$ (for $n = 2, 3$ and
$8 \le n \le 15$), ties it for $n = 1$, $4 \le n \le 7$ and $16 \le n \le 31$,
and is shorter for $n \ge 32$. Patterns in graph mining are small and data graphs
are large, so $\delta$ costs patterns almost nothing and saves bits on the data.
$\omega$ is asymptotically shortest, but it is longer than $\delta$ for every
number up to far beyond any graph's size.

All three codes send $1$ as a single bit, which the [views](#views) below rely
on.

## Fixed-Length Code

The fixed-length code $U_s$ sends a value $x \in \lbrace 0, \ldots, s - 1 \rbrace$,
where $s$ is known, as $x$ in binary in $\lceil \lg s \rceil$ bits, padded with
leading zeros. $U_1$ takes no bits.

## Subset Code

The subset code $U_{N,k}$ sends a $k$-element subset $S$ of
$\lbrace 0, \ldots, N - 1 \rbrace$, where $N$ and $k$ are known, as its **rank**:
its position, counting from $0$, in the list of all $k$-element subsets in
lexicographic order. Each subset is written as its elements in increasing order,
and these sequences are compared element by element. The rank is sent with
$U_{\binom{N}{k}}$, in $\lceil \lg \binom{N}{k} \rceil$ bits.

For example, the 2-subsets of $\lbrace 0, 1, 2, 3 \rbrace$ in order are
$\lbrace 0,1 \rbrace$, $\lbrace 0,2 \rbrace$, $\lbrace 0,3 \rbrace$,
$\lbrace 1,2 \rbrace$, $\lbrace 1,3 \rbrace$ and $\lbrace 2,3 \rbrace$, so
$\lbrace 1,3 \rbrace$ has rank $4$. Ranking and unranking are standard; see D. L.
Kreher and D. R. Stinson, *Combinatorial Algorithms: Generation, Enumeration, and
Search*, CRC Press, 1999, section 2.3
([publisher's page](https://www.routledge.com/Combinatorial-Algorithms-Generation-Enumeration-and-Search/Kreher-Stinson/p/book/9780849339882),
[authors' companion site](https://pages.mtu.edu/~kreher/cages/PREF/PREF.html)). The
Wikipedia article on the
[combinatorial number system](https://en.wikipedia.org/wiki/Combinatorial_number_system)
describes the closely related colexicographic ranking for free.

## Matrix Code

The matrix code $\Gamma_{m,n}$ sends a $0/1$ matrix $X$ with $m$ rows and $n$
columns, where $m$ and $n$ are known. Number the cells row by row, so the cell in
row $r$ and column $c$ is cell $rn + c$, and let $P$ be the set of cells holding
a one, with $k = \lvert P \rvert$. Then

$$\Gamma_{m,n}(X) = \iota\big(c(k, n)\big)\ U_{mn,k}(P),$$

and $\Gamma_{m,0}(X) = \epsilon$. The **count function** $c$ turns $k$ into a
positive integer, and the receiver inverts it. There are three choices:

| Count Function | $c(k, n)$ | Requires |
| --- | --- | --- |
| $k - n + 1$ (default) | $k - n + 1$ | a one in every column, so $k \ge n$ |
| $k$ | $k$ | $k \ge 1$ |
| $k + 1$ | $k + 1$ | nothing |

**Why $k - n + 1$ is the default.** Every column of an incidence matrix has a one,
since every edge has at least one vertex. So $k \ge n$, and the first $n$ ones
carry no information. For a simple graph the integer sent is
$\lvert E \rvert + 1$ instead of $2 \lvert E \rvert$. For each matrix of a
directed graph without hyperedges it is $1$, a single bit.

## Incidence Matrices

Fix an order $v_1, \ldots, v_{\lvert V \rvert}$ of the vertices and an order
$e_1, \ldots, e_{\lvert E \rvert + \lvert A \rvert}$ of the edges in which every
undirected edge comes before every directed edge. (The canonical form below
chooses these orders.) The graph has two incidence matrices, with rows for
vertices and columns for edges:

- $I^{+}$ has a column for every edge. $I^{+}_{ij} = 1$ when $e_j$ is undirected
  and $v_i \in e_j$, or $e_j = (T, H)$ is directed and $v_i \in H$.
- $I^{-}$ has a column for every directed edge $e_j = (T, H)$, with
  $I^{-}_{ij} = 1$ when $v_i \in T$.

## Label Codes

Each part of the graph (vertices, undirected edges, directed edges) is labeled in
one of three ways, and its labels are sent in the order of the incidence
matrices' rows or columns. With $s$ the size of the part's alphabet and
$x_1, x_2, \ldots$ its elements in order, the part's label code is:

- **Unlabeled:** $\epsilon$.
- **Labeled:** $U_s(\varphi(x_1))\ U_s(\varphi(x_2)) \cdots$. When $s = 1$ this
  takes no bits.
- **Multi-labeled:** let $M = \max_i \lvert \varphi(x_i) \rvert$ (or $M = 1$ if
  the part has no elements) and $b = \lceil \lg M \rceil$. The code is
  $\iota(b + 1)$ followed, for each element $x_i$ in order, by
  $U_{2^b}(\lvert \varphi(x_i) \rvert - 1)$ and then
  $U_{s,k}(\varphi(x_i))$ with $k = \lvert \varphi(x_i) \rvert$.

## The Graph Code

The codeword of a graph $G$, with its vertices and edges in canonical order, is

$$C(G) = \iota(\lvert V \rvert)\ [\iota(\lvert E \rvert + 1)]\ [\iota(\lvert A \rvert + 1)]\ \Gamma_{\lvert V \rvert, \lvert E \rvert + \lvert A \rvert}(I^{+})\ [\Gamma_{\lvert V \rvert, \lvert A \rvert}(I^{-})]\ [\Lambda_V]\ [\Lambda_E]\ [\Lambda_A],$$

where $\Lambda_V$, $\Lambda_E$ and $\Lambda_A$ are the label codes of the three
parts, and each bracketed part is present only when the type has it:

| Part | Present When |
| --- | --- |
| $\iota(\lvert E \rvert + 1)$ | the type allows undirected edges |
| $\iota(\lvert A \rvert + 1)$ and $\Gamma(I^{-})$ | the type allows directed edges |
| $\Lambda_V$ | vertices are labeled or multi-labeled |
| $\Lambda_E$ | the type allows undirected edges, and they are labeled or multi-labeled |
| $\Lambda_A$ | the type allows directed edges, and they are labeled or multi-labeled |

Whether a type allows hyperedges, parallel edges or loops changes nothing in the
codeword; it only restricts which graphs are valid.

**Decoding** reads the parts in the same order. The counts give the matrices'
sizes, and the matrices give each edge's vertices: an undirected edge's vertex
set is its $I^{+}$ column, and a directed edge's head and tail are its $I^{+}$
and $I^{-}$ columns. A codeword that runs out early, leaves bits over, or
describes a graph outside the agreed type is invalid. Every part is prefix-free,
so the whole code is, and codewords can be concatenated and still decoded one
after another.

## Codeword Lengths

Let $k^{+}$ and $k^{-}$ be the numbers of ones in $I^{+}$ and $I^{-}$, and let
$n^{+} = \lvert E \rvert + \lvert A \rvert$ and $n^{-} = \lvert A \rvert$ be
their numbers of columns. The length of $C(G)$ is

$$L(G) = L_\iota(\lvert V \rvert) + [L_\iota(\lvert E \rvert + 1)] + [L_\iota(\lvert A \rvert + 1)] + L_\Gamma(n^{+}, k^{+}) + [L_\Gamma(n^{-}, k^{-})] + [L(\Lambda_V)] + [L(\Lambda_E)] + [L(\Lambda_A)],$$

where $L_\Gamma(n, k) = L_\iota(c(k, n)) + \lceil \lg \binom{\lvert V \rvert n}{k} \rceil$
when $n > 0$, and $L_\Gamma(0, k) = 0$. It depends only on counts and label set
sizes, not on the order of the vertices and edges, so it needs no canonical
form.

The **theoretical length** replaces each $\lceil \lg x \rceil$ from a
fixed-length or subset code with $\lg x$. The integer codes and the $b$-bit set
sizes keep their exact lengths.

## Views

A graph of one type is also a graph of any more general type (an unlabeled part
gets one label from an alphabet of size $1$). Its codeword length then changes by
a constant that depends only on the two types:

| Change of Type | Extra Bits |
| --- | --- |
| undirected or directed to mixed | $L_\iota(1) = 1$, for the codeword $\iota(1)$ that sends the new count of edges plus one (there are none, so the value is $1$); plus $1$ if the new kind of edge is multi-labeled |
| allowing hyperedges, parallel edges or loops | $0$ |
| unlabeled to labeled | $0$, since $U_1$ takes no bits |
| unlabeled or labeled to multi-labeled | $L_\iota(1) = 1$ per part, for the codeword $\iota(b + 1) = \iota(1)$ |

So the pattern that compresses a dataset best is the same whichever type the data
is viewed as. [Compression](compression.md) keeps this property in every mode
except collapsing; the lossless modes need a
[header](compression.md#the-header) for it.

## Canonical Forms

Isomorphic graphs must get the same codeword, so the vertices and edges are put
in a **canonical order** first. Two canonical forms are defined. They give
codewords of the same length.

Both use these definitions:

- The **relation** of a vertex $v$ to an edge $e$ is a symbol: $0$ when $v$ is
  only in $e$'s tail; $2$ when $v$ is in an undirected edge, or only in a directed
  edge's head; and $3$ when $v$ is in both the tail and the head. Unrelated pairs
  have no symbol.
- The **key** of a label set $S$ is the pair ($\lvert S \rvert$, the labels of $S$
  in increasing order).
- Tuples and sequences compare **lexicographically**: element by element, with a
  proper prefix before any longer sequence.

### Refined Canonical Form (Default)

An individualization-refinement search, in the style of nauty (B. D. McKay and A.
Piperno, ["Practical graph isomorphism, II"](https://doi.org/10.1016/j.jsc.2013.09.003),
*Journal of Symbolic Computation* 60, 2014; free copy on
[arXiv](https://arxiv.org/abs/1301.1493)). It is fast on almost all graphs.

**Components.** The graph is split into its connected components: two vertices
are in the same component when a chain of edges joins them, and a vertex in no
edge is a component of its own. Each component gets its own search, below, which
gives it a vertex order and a certificate. The components are put in order of
their certificates, smallest first, and the vertex order of the graph lists
their vertex orders one after another. The edge order and the graph's
certificate then come from this vertex order as at a leaf (below). Components
with equal certificates are isomorphic, so their order among themselves does not
change the codeword.

**Ordered partitions.** Within a component, the vertices and the edges are its
**nodes**. An ordered partition is a sequence of **cells**: non-empty sets of
nodes that together hold every node once. A cell is named by its **position**,
the number of nodes in the cells before it.

**Initial partition.** Give each node a key: for a vertex,
$(0, \text{label key})$; for an undirected edge, $(1, \text{label key})$; for a
directed edge, $(2, \text{label key})$. The cells are the groups of nodes with
equal keys, in increasing order of key.

**Refinement.** Refinement takes a partition and a queue of cells waiting to be
used as **splitters**. While the queue is not empty, take the cell at its front,
$S$. For every node $x$, count the members of $S$ related to $x$ with relation
$3$, with relation $2$ and with relation $0$; the triple of these counts is $x$'s
**count key**. Then go through the cells in order. A cell whose members do not
all have the same count key is replaced, in place, by its **fragments**: the
groups of its members with equal count keys, in increasing order of count key.
If the cell was waiting in the queue, its first fragment keeps its place there
(it has the same position) and the other fragments join the back of the queue,
in order. Otherwise every fragment except the largest (the first largest, on a
tie) joins the back of the queue, in order. Refinement ends when the queue is
empty.

**Search tree.** The root is the initial partition, refined with every cell in
the queue, in order. At a node, the **target cell** is the first cell of
vertices with two or more members. If there is none, every vertex has a cell of
its own and the node is a leaf. Otherwise the node has a child for each vertex
$w$ of the target cell: take $w$ out of the target cell into a new cell of its
own, just before the rest of the target cell, and refine with only $w$'s cell
in the queue.

**Leaf certificate.** At a leaf, the vertex order lists the vertices in the
order of their cells, and $\mathrm{row}(v)$ is the position of $v$ in it. The
column of an edge $e$ is the pair ($0$ if $e$ is undirected or $1$ if directed,
the sorted list of pairs $(\mathrm{row}(v), \text{relation})$ over the vertices
$v$ of $e$). The edge order sorts the edges by (column, label key). The
certificate is the triple:

1. the columns, in edge order;
2. the vertex label keys, in vertex order;
3. the edge label keys, in edge order.

A component's vertex order is the one of the leaf with the smallest
certificate. Leaves with equal certificates give the same codeword, so any of
them will do. A search may skip subtrees that an automorphism maps onto subtrees
already searched, and the children of vertices that are in exactly the same
edges as a vertex already tried; this does not change the result.

Refining with splitters, as nauty does, costs time in proportion to the edges
next to the cells that split rather than to the whole graph, and searching each
component on its own keeps a graph with many small, alike components from
multiplying the work.

### Lexmin Canonical Form

The order that gives the smallest incidence matrix. It is easy to state but
expensive to find, so it suits only small graphs. Write the incidence matrix with
a cell for every vertex and edge, holding $-1$ when the vertex is only in the
edge's tail, $0$ when it is not in the edge, $+1$ when it is in an undirected
edge or only in a directed edge's head, and $\pm 1$ when it is in both the tail
and the head, ordered $-1 < 0 < +1 < \pm 1$. The canonical order minimizes, in
this priority:

1. the matrix's cells, read row by row;
2. the sequence of vertex label keys;
3. the sequence of undirected edge label keys;
4. the sequence of directed edge label keys.

## Worked Example

The simple graph [`graph`](graph-types.md#graph-a-simple-graph), with
$\iota = \delta$, $c(k, n) = k - n + 1$ and the refined canonical form. It is a
simple graph, so

$$C(G) = \delta(\lvert V \rvert)\ \delta(\lvert E \rvert + 1)\ \Gamma_{6,5}(I^{+}).$$

The refined canonical form puts the vertices in the order $e, f, a, c, d, b$ and
the edges in the order $ef, ab, cd, bc, bd$, so

$$
I^{+} =
\begin{array}{c|ccccc}
 & ef & ab & cd & bc & bd \\
\hline
e & 1 & 0 & 0 & 0 & 0 \\
f & 1 & 0 & 0 & 0 & 0 \\
a & 0 & 1 & 0 & 0 & 0 \\
c & 0 & 0 & 1 & 1 & 0 \\
d & 0 & 0 & 1 & 0 & 1 \\
b & 0 & 1 & 0 & 1 & 1
\end{array}
$$

| Part | Value | Bits |
| --- | --- | --- |
| $\delta(\lvert V \rvert)$ | $\delta(6)$ | `01110` |
| $\delta(\lvert E \rvert + 1)$ | $\delta(6)$ | `01110` |
| count in $\Gamma_{6,5}(I^{+})$ | $k = 10$ ones and $n = 5$ columns, so $\delta(10 - 5 + 1) = \delta(6)$ | `01110` |
| ones in $\Gamma_{6,5}(I^{+})$ | cells $\lbrace 0, 5, 11, 17, 18, 22, 24, 26, 28, 29 \rbrace$ have rank $8662461$ of $\binom{30}{10} = 30045015$, sent in $\lceil \lg 30045015 \rceil = 25$ bits | `0100001000010110110111101` |

The codeword is `01110 01110 01110 0100001000010110110111101`, 40 bits. Its
theoretical length is $15 + \lg 30045015 \approx 39.841$ bits.

## Codewords of the Example Graphs

Each example graph from [Graph Types](graph-types.md#example-graphs),
[Graph Compression](compression.md#the-example) and [Anomalies](anomalies.md#example) in its
minimal type, with $\iota = \delta$, $c(k, n) = k - n + 1$ and the refined
canonical form, with spaces between the parts:

<!-- codewords -->
| Example | Codeword | Bits |
| --- | --- | --- |
| `graph` | `01110 01110 01110 0100001000010110110111101` | 40 |
| `directed-graph` | `01110 01111 1 001110100101010010100 1 000110111000000100000` | 54 |
| `mixed-graph` | `01110 01100 01111 01100 001000000111101011110011001001001110101 1 000110101111101100110` | 81 |
| `hypergraph-encoding` | `01110 01101 01110 001101100001010011101` | 36 |
| `multigraph` | `01100 00100000 1 010101010001010100101 1 000001110000101101101` | 57 |
| `graph-labeling` | `00100010 001010000 001010000 000000010110111111011110011100111100010011110100010111000011010001111100011011011100011111101000001010011 00000000010101101010 000001100001000100011100001011100000100001000` | 196 |
| `multigraph-labeling` | `01100 00100000 00100000 00010000111001011011110100 00000110 000010001001011000100` | 76 |
| `toy-labeled-graph` | `0011000000 0011000101 0011000101 0000000000000000000001110001110110101011100010111011111100100100011100111111111011101100101100010001010001111101000110101011100001011010000101011011100110001110001101111101010101001111110101001000001011101011000100001010010111000011001000011101011011110011100010010101100010011010111101111000011010000011010101000011101100011111101101011000000000001101010011110001001001011001111011101 000000000000000000000000001001001001001010010010011011011011011100100100101101110110110111111111 000001101100000110110000000110110000011011000110110001101100011011011011` | 583 |
| `toy-multi-labeled-graph-pattern` | `00100000 00100101 00100101 000010100001111010110011011001010010110011010100000011011110000101010111100 0101 1100101010000 1101001110010 1101101010110 1101111101111 1110001110101 1110011000100 1110011110100 1110100010110` | 207 |
| `compression-data` | `00100011 0100 00100110 010010100110101011011111000001010010011001000011000001001000110001100110 1000000011000010001001011110101010001101000001110001111111110 0000000101100000011010 00000101010000010100001010` | 201 |
| `compression-pattern` | `01100 01101 100001010000 111001001110 00000110 01010000` | 50 |
| `compression-collapsing` | `01101 01101 10110110000011 10001100101000 1011000111 10000001` | 56 |
| `compression-non-collapsing` | `01101 0100 01110 101111100110100001100 10000010000101110 0001111011 0000011010` | 72 |
| `orders` | `001011110 001011000 10001110011100010001101001101110010101110100100111100000111110011111111011100110000010111010110011010111110111100011011000111000001000010111010 10000000000000001000001110100001110100010011011110100011100000100011110011011101000100101111011011101000100101011001011010001001000110001010101 000001010011100000001010011100000001010011101000001010011000001010011000001010110000001010` | 394 |

In `graph-labeling`, each edge label takes $\lceil \lg 5 \rceil = 3$ bits,
although no edge uses $\rho$. In `toy-multi-labeled-graph-pattern`, $\Lambda_E$
takes no bits because $\lvert \Sigma_E \rvert = 1$. Its $\Lambda_V$ starts with
$\delta(3)$, since the largest set has four labels ($b = 2$). Then, for each
vertex, it sends its set size minus $1$ in two bits and its set's rank among the
4-subsets of the $15$ labels in $\lceil \lg \binom{15}{4} \rceil = 11$ bits.

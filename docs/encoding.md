# How Graphs Are Encoded

ITGM gives every [graph type](graph-types.md) a prefix-free binary code. A graph's
**codeword** is built from its incidence matrices, which also give the code its
name: the *incidence-matrix code*. Before any codeword is sent, the sender and
the receiver agree on three things:

- the **graph type**;
- the **alphabet sizes** $\lvert \Sigma_V \rvert$, $\lvert \Sigma_E \rvert$ and
  $\lvert \Sigma_A \rvert$;
- the **configuration** (`CodeConfig`): the integer code, the count code and the
  canonical form described below.

A codeword's length depends only on a few counts. So lengths, which is all that
mining needs, are cheap to compute. Concrete codewords also need a canonical
order of the vertices and edges, which is the expensive part.

This page defines the code from the bottom up, then works through the example
graphs. Logarithms are base 2: $\lg x = \log_2 x$.

## Building Blocks

### Integer Codes

Integers with no upper bound known in advance, such as the numbers of vertices,
edges and ones, are sent with a universal code for the positive integers. Three
are supported:

| Code | `CodeConfig(integer_code=…)` | Length $L(n)$ in bits | Definition |
| --- | --- | --- | --- |
| Elias $\delta$ (default) | `EliasDelta()` | $\lfloor \lg n \rfloor + 2 \lfloor \lg(\lfloor \lg n \rfloor + 1) \rfloor + 1$ | [Elias delta coding](https://en.wikipedia.org/wiki/Elias_delta_coding) |
| Elias $\gamma$ | `EliasGamma()` | $2 \lfloor \lg n \rfloor + 1$ | [Elias gamma coding](https://en.wikipedia.org/wiki/Elias_gamma_coding) |
| Elias $\omega$ | `EliasOmega()` | $L(1) = 1$ and $L(n) = \lfloor \lg n \rfloor + 1 + L(\lfloor \lg n \rfloor)$ | [Elias omega coding](https://en.wikipedia.org/wiki/Elias_omega_coding) |

All three come from P. Elias, "Universal codeword sets and representations of the
integers", *IEEE Transactions on Information Theory* 21(2), 1975.

Lengths in bits for some values of $n$:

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

All three codes send $1$ as a single bit. This keeps the cost of viewing a graph
as a more general type the same under each (see [Views](#views)).

### Fixed-Length Code

A value from $\lbrace 0, \ldots, s - 1 \rbrace$, where $s$ is known, is sent in
binary in $\lceil \lg s \rceil$ bits, padded with leading zeros. When $s = 1$ it
takes no bits.

### Subset Code

A $k$-element subset of $\lbrace 0, \ldots, N - 1 \rbrace$, where $N$ and $k$ are
known, is sent as its **rank**: its position, counting from $0$, in the list of
all such subsets in lexicographic order. Each subset is written as its elements
in increasing order, and these sequences are compared element by element. The
rank takes $\lceil \lg \binom{N}{k} \rceil$ bits. For example, the 2-subsets of
$\lbrace 0, 1, 2, 3 \rbrace$ in order are $\lbrace 0,1 \rbrace$,
$\lbrace 0,2 \rbrace$, $\lbrace 0,3 \rbrace$, $\lbrace 1,2 \rbrace$,
$\lbrace 1,3 \rbrace$ and $\lbrace 2,3 \rbrace$, so $\lbrace 1,3 \rbrace$ has
rank $4$. Ranking and unranking are standard; see D. L. Kreher and D. R. Stinson,
*Combinatorial Algorithms: Generation, Enumeration, and Search*, CRC Press, 1999,
section 2.3.

### Matrix Code

The matrix code $\Gamma_{m,n}$ sends a $0/1$ matrix with $m$ rows and $n$
columns, where $m$ and $n$ are known. Number the cells row by row, so the cell in
row $r$ and column $c$ is cell $rn + c$. Let $k$ be the number of ones.
$\Gamma_{m,n}$ sends:

1. a positive integer that gives $k$, chosen by the **count code** and written
   with the integer code;
2. the set of the ones' cell numbers, with the subset code ($N = mn$).

A matrix with no columns sends nothing. The count codes are:

| Count code | `CodeConfig(count_code=…)` | Integer sent | Works when |
| --- | --- | --- | --- |
| $k - n + 1$ (default) | `KMinusNPlus1()` | $k - n + 1$ | every column has a one |
| $k$ | `K()` | $k$ | $k \ge 1$ |
| $k + 1$ | `KPlus1()` | $k + 1$ | always |

**Why $k - n + 1$ is the default.** Every column of an incidence matrix has a one,
since every edge has at least one vertex. So $k \ge n$, and the first $n$ ones
carry no information. For a simple graph the integer sent is
$\lvert E \rvert + 1$ instead of $2 \lvert E \rvert$. For each matrix of a
directed graph without hyperedges it is $1$, a single bit.

## Incidence Matrices

The canonical form (below) orders the vertices and the edges, with every
undirected edge before every directed edge. Rows are vertices and columns are
edges, in that order. A graph has two matrices:

- $I^{+}$ has a column for every edge. An undirected edge's column has a one in
  the row of each of its vertices. A directed edge's column has a one in the row
  of each **head** vertex.
- $I^{-}$ has a column for every directed edge only, with a one in the row of
  each **tail** vertex.

## Labels

Labels are sent in the canonical order: first every vertex's labels, then every
undirected edge's, then every directed edge's. How a part's labels are sent
depends on its labeling, with $s$ the size of its alphabet:

- **None:** nothing.
- **Single:** each element's label with the fixed-length code, in
  $\lceil \lg s \rceil$ bits. An alphabet of one label takes no bits.
- **Multi:** let $M$ be the size of the part's largest label set ($M = 1$ if the
  part has no elements) and $b = \lceil \lg M \rceil$. Send $b + 1$ with the
  integer code. Then, for each element with label set $S$, send
  $\lvert S \rvert - 1$ in $b$ bits, then $S$ with the subset code ($N = s$,
  $k = \lvert S \rvert$).

## The Graph Code

A graph's codeword is, in order:

| Part | Sent when the directedness is |
| --- | --- |
| $\lvert V \rvert$, with the integer code | any |
| $\lvert E \rvert + 1$, with the integer code | undirected or mixed |
| $\lvert A \rvert + 1$, with the integer code | directed or mixed |
| $\Gamma_{\lvert V \rvert, \lvert E \rvert + \lvert A \rvert}(I^{+})$ | any |
| $\Gamma_{\lvert V \rvert, \lvert A \rvert}(I^{-})$ | directed or mixed |
| vertex labels | any, unless vertices are unlabeled |
| undirected edge labels | undirected or mixed, unless unlabeled |
| directed edge labels | directed or mixed, unless unlabeled |

The `hyper`, `multi` and `loops` flags change nothing in the codeword. They only
restrict which graphs are valid.

**Decoding** reads the parts in the same order. The counts give the matrices'
sizes, and the matrices give each edge's vertices: an undirected edge's vertex
set is its $I^{+}$ column, and a directed edge's head and tail are its $I^{+}$
and $I^{-}$ columns. The decoder rejects a codeword that runs out early, leaves
bits over, or describes a graph that is not of the agreed type. The code is
prefix-free, so codewords can be concatenated and still decoded one after
another.

### Codeword Lengths

The **exact length** is the number of bits in the codeword. It depends only on
$\lvert V \rvert$, $\lvert E \rvert$, $\lvert A \rvert$, the number of ones in
each matrix and the sizes of the label sets, so it needs no canonical form.

The **theoretical length** replaces each $\lceil \lg x \rceil$ in the
fixed-length, subset and matrix codes with $\lg x$. Integer codes and the $b$-bit
set sizes keep their exact lengths. Theoretical lengths are real numbers and are
smoother to optimize.

### Views

Viewing a graph as a more general type changes its codeword length by a constant
that depends only on the two types:

| Change of type | Extra bits |
| --- | --- |
| undirected or directed to mixed | $1$ (the new edge count is $1$), plus $1$ if the new kind of edge is multi-labeled |
| allowing hyperedges, parallel edges or loops | $0$ |
| unlabeled to single-labeled | $0$ (an alphabet of one label) |
| unlabeled or single-labeled to multi-labeled | $1$ per part (the integer $b + 1 = 1$) |

So the pattern that compresses a dataset best is the same whichever type the data
is viewed as.

## Canonical Forms

Isomorphic graphs must get the same codeword, so the encoder first puts the
vertices and edges in a canonical order. Two canonical forms are available,
chosen with `CodeConfig(canonical_form=…)`. They give codewords of the same
length.

Both use these definitions:

- The **relation** of a vertex $v$ to an edge $e$ is a symbol: $0$ when $v$ is
  only in $e$'s tail; $2$ when $v$ is in an undirected edge, or only in a directed
  edge's head; and $3$ when $v$ is in both the tail and the head. Unrelated pairs
  have no symbol.
- The **key** of a label set $S$ is the pair ($\lvert S \rvert$, the labels of $S$
  in increasing order).
- Tuples and sequences compare **lexicographically**: element by element, with a
  proper prefix before any longer sequence.

### Refined (Default)

`"refined"` is an individualization-refinement search, in the style of nauty
(B. D. McKay and A. Piperno, "Practical graph isomorphism, II", *Journal of
Symbolic Computation* 60, 2014). It is fast on almost all graphs.

**Colourings.** A colouring gives every vertex and every edge a colour, a
non-negative integer. To **rank** a list of keys, give each element the position
of its key in the sorted list of distinct keys.

**Initial colouring.** Rank these keys: for a vertex, $(0, \text{label key})$;
for an undirected edge, $(1, \text{label key})$; for a directed edge,
$(2, \text{label key})$.

**Refinement.** Repeat: give each vertex or edge $x$ the signature consisting of
its colour and the sorted list of pairs $(\text{relation}, \text{colour of } y)$
over every $y$ incident to $x$, and rank the signatures to get the new colouring.
Stop when a round does not increase the number of distinct colours, and keep that
round's colouring.

**Search tree.** The root is the refined initial colouring. At a node, the
**target cell** is the set of vertices sharing the smallest colour that two or
more vertices share. If there is none, every vertex has its own colour and the
node is a leaf. Otherwise the node has a child for each vertex $w$ of the target
cell: give $w$ the colour $2c$ and every other vertex and edge the colour
$2c + 1$, where $c$ is its current colour; then rank and refine.

**Leaf certificate.** At a leaf, the vertex order sorts the vertices by colour,
and $\operatorname{row}(v)$ is the position of $v$ in it. The column of an edge
$e$ is the pair ($0$ if $e$ is undirected or $1$ if directed, the sorted list of
pairs $(\operatorname{row}(v), \text{relation})$ over the vertices $v$ of $e$).
The edge order sorts the edges by (column, label key). The certificate is the
triple:

1. the columns, in edge order;
2. the vertex label keys, in vertex order;
3. the edge label keys, in edge order.

The canonical order is the vertex and edge order of the leaf with the smallest
certificate. Leaves with equal certificates give the same codeword, so any of
them will do. An implementation may skip subtrees that an automorphism maps onto
subtrees already searched, as ITGM's does; this does not change the result.

### Lexmin

`"lexmin"` is the order that gives the smallest incidence matrix. It is easy to
state but expensive to find, so use it only on small graphs. Write the incidence
matrix with a cell for every vertex and edge, holding $-1$ when the vertex is only
in the edge's tail, $0$ when it is not in the edge, $+1$ when it is in an
undirected edge or only in a directed edge's head, and $\pm 1$ when it is in both
the tail and the head, ordered $-1 < 0 < +1 < \pm 1$. The canonical order
minimizes, in this priority:

1. the matrix's cells, read row by row;
2. the sequence of vertex label keys;
3. the sequence of undirected edge label keys;
4. the sequence of directed edge label keys.

## Worked Example

The [path](graph-types.md#path-a-simple-graph) $a - b - c - d$ under the default
configuration ($\delta$, $k - n + 1$, refined). It is a simple graph, so its
codeword is $\lvert V \rvert$, $\lvert E \rvert + 1$, then
$\Gamma_{4,3}(I^{+})$.

The refined canonical form puts the vertices in the order $a, d, b, c$ and the
edges in the order $\lbrace a,b \rbrace, \lbrace c,d \rbrace, \lbrace b,c \rbrace$,
so

$$
I^{+} =
\begin{array}{c|ccc}
 & \lbrace a,b \rbrace & \lbrace c,d \rbrace & \lbrace b,c \rbrace \\
\hline
a & 1 & 0 & 0 \\
d & 0 & 1 & 0 \\
b & 1 & 0 & 1 \\
c & 0 & 1 & 1
\end{array}
$$

| Part | Value | Bits |
| --- | --- | --- |
| $\lvert V \rvert$ | $\delta(4)$ | `01100` |
| $\lvert E \rvert + 1$ | $\delta(4)$ | `01100` |
| $I^{+}$ count | $k = 6$ ones and $n = 3$ columns, so $\delta(6 - 3 + 1) = \delta(4)$ | `01100` |
| $I^{+}$ ones | cells $\lbrace 0, 4, 6, 8, 10, 11 \rbrace$ have rank $434$ of $\binom{12}{6} = 924$, sent in $\lceil \lg 924 \rceil = 10$ bits | `0110110010` |

The codeword is `01100 01100 01100 0110110010`, 25 bits. Its theoretical length
is $15 + \lg 924 \approx 24.852$ bits.

## Codewords of the Example Graphs

Each example graph from [Graph Types](graph-types.md#example-graphs) in its
minimal type, under the default configuration, with spaces between the parts:

<!-- codewords -->
| Example | Codeword | Bits |
| --- | --- | --- |
| `path` | `01100 01100 01100 0110110010` | 25 |
| `directed` | `01100 01100 1 10011101 1 00011110` | 28 |
| `mixed` | `01100 01100 01100 01100 000100111001101011001 1 00011110` | 50 |
| `hypergraph` | `01110 01101 01110 001101100001010011101` | 36 |
| `multigraph` | `01100 01101 01101 01011100000100` | 29 |
| `labeled-path` | `01100 01100 01100 0110100100 0011 001` | 32 |
| `labeled-mixed` | `01100 01100 01100 01100 000100111001101011001 1 00011110 0011 010` | 57 |
| `multi-labeled-path` | `01100 01100 01100 0110110010 0100 00 00 01 1` | 36 |

In `labeled-mixed` the directed edges' labels take no bits, because
$\lvert \Sigma_A \rvert = 1$. In `multi-labeled-path` the label part starts with
$\delta(2)$, since the largest set has two labels ($b = 1$). Then, for each
vertex, it sends its set size minus $1$ in one bit and its set's rank among the
subsets of $\lbrace A, B \rbrace$ of that size.

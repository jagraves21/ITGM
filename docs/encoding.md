# How Graphs Are Encoded

This page defines the **incidence-matrix code**, a prefix-free binary code for
every [graph type](graph-types.md). A graph's codeword is built from a few
counts, its incidence matrices and its labels, using standard codes for integers
and subsets. The last section describes how ITGM exposes the code.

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
is viewed as.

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

**Colorings.** A coloring gives every vertex and every edge a color, a
non-negative integer. To **rank** a list of keys, give each element the position
of its key in the sorted list of distinct keys.

**Initial coloring.** Rank these keys: for a vertex, $(0, \text{label key})$;
for an undirected edge, $(1, \text{label key})$; for a directed edge,
$(2, \text{label key})$.

**Refinement.** Repeat: give each vertex or edge $x$ the signature consisting of
its color and the sorted list of pairs $(\text{relation}, \text{color of } y)$
over every $y$ incident to $x$, and rank the signatures to get the new coloring.
Stop when a round does not increase the number of distinct colors, and keep that
round's coloring.

**Search tree.** The root is the refined initial coloring. At a node, the
**target cell** is the set of vertices sharing the smallest color that two or
more vertices share. If there is none, every vertex has its own color and the
node is a leaf. Otherwise the node has a child for each vertex $w$ of the target
cell: give $w$ the color $2c$ and every other vertex and edge the color $2c + 1$,
where $c$ is its current color; then rank and refine.

**Leaf certificate.** At a leaf, the vertex order sorts the vertices by color,
and $\mathrm{row}(v)$ is the position of $v$ in it. The column of an edge $e$ is
the pair ($0$ if $e$ is undirected or $1$ if directed, the sorted list of pairs
$(\mathrm{row}(v), \text{relation})$ over the vertices $v$ of $e$). The edge
order sorts the edges by (column, label key). The certificate is the triple:

1. the columns, in edge order;
2. the vertex label keys, in vertex order;
3. the edge label keys, in edge order.

The canonical order is the vertex and edge order of the leaf with the smallest
certificate. Leaves with equal certificates give the same codeword, so any of
them will do. A search may skip subtrees that an automorphism maps onto subtrees
already searched; this does not change the result.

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

The [path](graph-types.md#path-a-simple-graph) $a - b - c - d$, with
$\iota = \delta$, $c(k, n) = k - n + 1$ and the refined canonical form. It is a
simple graph, so

$$C(G) = \delta(\lvert V \rvert)\ \delta(\lvert E \rvert + 1)\ \Gamma_{4,3}(I^{+}).$$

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
| $\delta(\lvert V \rvert)$ | $\delta(4)$ | `01100` |
| $\delta(\lvert E \rvert + 1)$ | $\delta(4)$ | `01100` |
| count in $\Gamma_{4,3}(I^{+})$ | $k = 6$ ones and $n = 3$ columns, so $\delta(6 - 3 + 1) = \delta(4)$ | `01100` |
| ones in $\Gamma_{4,3}(I^{+})$ | cells $\lbrace 0, 4, 6, 8, 10, 11 \rbrace$ have rank $434$ of $\binom{12}{6} = 924$, sent in $\lceil \lg 924 \rceil = 10$ bits | `0110110010` |

The codeword is `01100 01100 01100 0110110010`, 25 bits. Its theoretical length
is $15 + \lg 924 \approx 24.852$ bits.

## Codewords of the Example Graphs

Each example graph from [Graph Types](graph-types.md#example-graphs) in its
minimal type, with $\iota = \delta$, $c(k, n) = k - n + 1$ and the refined
canonical form, with spaces between the parts:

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

In `labeled-mixed`, $\Lambda_A$ takes no bits because $\lvert \Sigma_A \rvert = 1$.
In `multi-labeled-path`, $\Lambda_V$ starts with $\delta(2)$, since the largest
set has two labels ($b = 1$). Then, for each vertex, it sends its set size minus
$1$ in one bit and its set's rank among the subsets of $\lbrace A, B \rbrace$ of
that size.

## The Code in ITGM

`itgm.codes.GraphCode(graph_type, alphabets, config)` implements $C$ for one
graph type and set of alphabet sizes, with `encode`, `decode` and `length` (pass
`theoretical=True` for the theoretical length). The choices above are fields of
`CodeConfig`:

| Choice | `CodeConfig` Field | Options |
| --- | --- | --- |
| integer code $\iota$ | `integer_code` | `EliasDelta()` (default), `EliasGamma()`, `EliasOmega()` |
| count function $c$ | `count_code` | `KMinusNPlus1()` (default), `K()`, `KPlus1()` |
| canonical form | `canonical_form` | `"refined"` (default), `"lexmin"` |

The graph type is a `GraphType` (see
[Graph Types in ITGM](graph-types.md#graph-types-in-itgm)), and `view_offset(t1, t2)`
gives the extra bits of a view. ITGM's refined search skips subtrees using the
automorphisms it finds.

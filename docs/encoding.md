# How graphs are encoded

ITGM gives every [graph type](graph-types.md) a prefix-free binary code. A graph's
**codeword** is built from its incidence matrices, which also give the code its
name: the *incidence-matrix code*. Before any codeword is sent, the sender and
the receiver agree on three things:

- the **graph type**;
- the **alphabet sizes** for vertex, undirected edge and directed edge labels;
- the **configuration** (`CodeConfig`): the integer code, the count code and the
  canonical form described below.

A codeword's length depends only on a few counts. So lengths, which is all that
mining needs, are cheap to compute. Concrete codewords also need a canonical
order of the vertices and edges, which is the expensive part.

This page defines the code from the bottom up, then works through the example
graphs. Logarithms are base 2, and `lg` is `log₂`.

## Building blocks

### Integer codes

Integers that have no upper bound known in advance (counts of vertices, edges
and ones) are sent with a universal code for the positive integers. Three are
supported:

| Code | `CodeConfig(integer_code=…)` | Length of n in bits | Definition |
| --- | --- | --- | --- |
| Elias δ (default) | `EliasDelta()` | ⌊lg n⌋ + 2⌊lg(⌊lg n⌋ + 1)⌋ + 1 | [Elias delta coding](https://en.wikipedia.org/wiki/Elias_delta_coding) |
| Elias γ | `EliasGamma()` | 2⌊lg n⌋ + 1 | [Elias gamma coding](https://en.wikipedia.org/wiki/Elias_gamma_coding) |
| Elias ω | `EliasOmega()` | ⌊lg n⌋ + 1 + the length of ω(⌊lg n⌋), with ω(1) one bit | [Elias omega coding](https://en.wikipedia.org/wiki/Elias_omega_coding) |

All three come from P. Elias, "Universal codeword sets and representations of the
integers", *IEEE Transactions on Information Theory* 21(2), 1975.

Lengths in bits for some values:

| n | 1 | 2 | 4 | 16 | 32 | 100 | 1,000 | 10⁶ | 10⁹ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| γ | 1 | 3 | 5 | 9 | 11 | 13 | 19 | 39 | 59 |
| δ | 1 | 4 | 5 | 9 | 10 | 11 | 16 | 28 | 38 |
| ω | 1 | 3 | 6 | 11 | 12 | 13 | 17 | 31 | 41 |

**Why δ is the default.** An ideal code for integers spends about lg n bits on
n. γ spends about 2 lg n, so it doubles the cost of every count in a large graph.
δ spends lg n + 2 lg lg n + 1, which is close to ideal. It is never more than one
bit longer than γ (for n = 2, 3 and 8 to 15), ties it for n = 1, 4 to 7 and 16
to 31, and is shorter from 32 on. Patterns in graph mining are small and data
graphs are large, so δ costs patterns almost nothing and saves bits on the data.
ω is asymptotically shortest, but it is longer than δ for every number up to far
beyond any graph's size.

All three codes send 1 as a single bit. This keeps the cost of viewing a graph
as a more general type the same under each (see [Views](#views)).

### Fixed-length code

A value from `0 … s − 1`, where s is known, is sent in binary in ⌈lg s⌉ bits,
padded with leading zeros. When s = 1 this takes no bits.

### Subset code

A k-element subset of `0 … N − 1`, where N and k are known, is sent as its
**rank**: its position, counting from 0, in the list of all such subsets in
lexicographic order. Each subset is written as its elements in increasing order,
and the lists are compared element by element. The rank takes ⌈lg C(N, k)⌉ bits,
where C(N, k) is the binomial coefficient. For example, the 2-subsets of
`0 … 3` in order are {0,1}, {0,2}, {0,3}, {1,2}, {1,3} and {2,3}, so {1,3} has
rank 4. Ranking and unranking are standard; see D. L. Kreher and D. R. Stinson,
*Combinatorial Algorithms: Generation, Enumeration, and Search*, CRC Press, 1999,
section 2.3.

### Matrix code Γ

Γ sends a 0/1 matrix with m rows and n columns, where m and n are known. Number
the cells row by row, so the cell in row r and column c is cell r·n + c. Let k be
the number of ones. Γ sends:

1. a positive integer that gives k, chosen by the **count code** and written with
   the integer code;
2. the set of the ones' cell numbers, with the subset code (N = mn).

A matrix with no columns sends nothing. The count codes are:

| Count code | `CodeConfig(count_code=…)` | Integer sent | Works when |
| --- | --- | --- | --- |
| k − n + 1 (default) | `KMinusNPlus1()` | k − n + 1 | every column has a 1 |
| k | `K()` | k | k ≥ 1 |
| k + 1 | `KPlus1()` | k + 1 | always |

**Why k − n + 1 is the default.** Every column of an incidence matrix has a 1,
since every edge has at least one vertex. So k ≥ n, and the first n ones carry
no information. For a simple graph, the integer sent is |E| + 1 instead of
2|E|. For each matrix of a directed graph without hyperedges it is 1, a single
bit.

## Incidence matrices

The canonical form (below) orders the vertices and the edges, with every
undirected edge before every directed edge. Rows are vertices and columns are
edges, in that order. A graph has two matrices:

- **I⁺** has a column for every edge. An undirected edge's column has a 1 in the
  row of each of its vertices. A directed edge's column has a 1 in the row of
  each **head** vertex.
- **I⁻** has a column for every directed edge only, with a 1 in the row of each
  **tail** vertex.

## Labels

Labels are sent in the canonical order: first every vertex's labels, then every
undirected edge's, then every directed edge's. How a part's labels are sent
depends on its labeling flag, with s the size of its alphabet:

- **none:** nothing.
- **single:** each element's label with the fixed-length code (⌈lg s⌉ bits). An
  alphabet of one label takes no bits.
- **multi:** let M be the size of the largest label set in the part (1 if the
  part has no elements) and b = ⌈lg M⌉. Send b + 1 with the integer code. Then,
  for each element, send the size of its set minus 1 in b bits, then the set with
  the subset code (N = s).

## The graph code

A graph's codeword is, in order:

| Part | Sent when the type's directedness is |
| --- | --- |
| \|V\| (integer code) | any |
| \|E\| + 1, the number of undirected edges plus 1 (integer code) | undirected or mixed |
| \|A\| + 1, the number of directed edges plus 1 (integer code) | directed or mixed |
| I⁺ with Γ (\|V\| rows, \|E\| + \|A\| columns) | any |
| I⁻ with Γ (\|V\| rows, \|A\| columns) | directed or mixed |
| vertex labels | any, unless vertices are unlabeled |
| undirected edge labels | undirected or mixed, unless unlabeled |
| directed edge labels | directed or mixed, unless unlabeled |

The hyper, multi and loops flags change nothing in the codeword. They only
restrict which graphs are valid.

**Decoding** reads the parts in the same order. The counts give the matrices'
sizes, and the matrices give each edge's vertices: an undirected edge's vertex
set is its I⁺ column, and a directed edge's head and tail are its I⁺ and I⁻
columns. The decoder rejects a codeword that runs out early, leaves bits over, or
describes a graph that is not of the agreed type. The code is prefix-free, so
codewords can be concatenated and still decoded one after another.

### Codeword lengths

The **exact length** is the number of bits in the codeword. It depends only on
|V|, |E|, |A|, the number of ones in each matrix and the label set sizes, so it
needs no canonical form.

The **theoretical length** replaces each ⌈lg x⌉ in the fixed-length, subset and
matrix codes with lg x. Integer codes and the b-bit set sizes keep their exact
lengths. Theoretical lengths are real numbers and are smoother to optimize.

### Views

Viewing a graph as a more general type changes its codeword length by a constant
that depends only on the two types:

| Change of type | Extra bits |
| --- | --- |
| undirected or directed to mixed | 1 (the new edge count is 1, one bit), plus 1 if the new kind of edge is multi-labeled |
| allowing hyperedges, parallel edges or loops | 0 |
| unlabeled to single-labeled | 0 (one-label alphabet) |
| unlabeled or single-labeled to multi-labeled | 1 per part (the integer b + 1 = 1) |

So the graph that compresses a dataset best is the same whichever type the data
is viewed as.

## Canonical forms

Isomorphic graphs must get the same codeword, so the encoder first puts the
vertices and edges in a canonical order. Two canonical forms are available,
chosen with `CodeConfig(canonical_form=…)`. They give codewords of the same
length.

Both use these definitions:

- The **relation** of a vertex v to an edge e is a symbol: 0 when v is only in
  e's tail, 2 when v is in an undirected edge or only in a directed edge's head,
  and 3 when v is in both the tail and the head. Unrelated pairs have no symbol.
- The **key** of a label set is the pair (its size, its labels in increasing
  order).
- Tuples and sequences compare **lexicographically**: element by element, with a
  proper prefix before any longer sequence.

### `"refined"` (default)

An individualization-refinement search, in the style of nauty (B. D. McKay and A.
Piperno, "Practical graph isomorphism, II", *Journal of Symbolic Computation*
60, 2014). It is fast on almost all graphs.

**Colourings.** A colouring gives every vertex and every edge a colour, a
non-negative integer. To **rank** a list of keys, give each element the position
of its key in the sorted list of distinct keys.

**Initial colouring.** Rank these keys: for a vertex, (0, label key); for an
undirected edge, (1, label key); for a directed edge, (2, label key).

**Refinement.** Repeat: give each vertex or edge x the signature (colour of x,
the sorted list of (relation, colour of y) over every y incident to x), and rank
the signatures to get the new colouring. Stop when a round does not increase the
number of distinct colours, and keep that round's colouring.

**Search tree.** The root is the refined initial colouring. At a node, the
**target cell** is the set of vertices sharing the smallest colour that two or
more vertices share. If there is none, every vertex has its own colour and the
node is a leaf. Otherwise the node has a child for each vertex w of the target
cell: give w the colour 2c and every other vertex and edge the colour 2c + 1,
where c is its current colour; then rank and refine.

**Leaf certificate.** At a leaf, the vertex order sorts the vertices by colour,
and row(v) is v's position in it. The column of an edge e is (0 if undirected or
1 if directed, the sorted list of (row(v), relation) over e's vertices). The edge
order sorts the edges by (column, label key). The certificate is the triple:

1. the columns, in edge order;
2. the vertex label keys, in vertex order;
3. the edge label keys, in edge order.

The canonical order is the vertex and edge order of the leaf with the smallest
certificate. Leaves with equal certificates give the same codeword, so any of
them will do. An implementation may skip subtrees that an automorphism maps onto
subtrees already searched, as ITGM's does; this does not change the result.

### `"lexmin"`

The order that gives the smallest incidence matrix. It is easy to state but
expensive to find, so use it only on small graphs. Write the incidence matrix
with a cell for every vertex and edge: the relation symbol, or 1 when they are
unrelated, so that −1 (tail) < 0 (none) < +1 < ±1 (tail and head). The canonical
order minimizes, in this priority:

1. the matrix's cells, read row by row;
2. the sequence of vertex label keys;
3. the sequence of undirected edge label keys;
4. the sequence of directed edge label keys.

## Worked example

The [`path`](graph-types.md#path-a-simple-graph) a – b – c – d under the default
configuration (δ, k − n + 1, `"refined"`). Its type is the simple graph, so the
codeword is |V|, |E| + 1, then Γ(I⁺).

The refined canonical order puts the vertices in the order a, d, b, c and the
edges in the order ab, cd, bc. I⁺ is then:

| | ab | cd | bc |
| --- | --- | --- | --- |
| a | 1 | 0 | 0 |
| d | 0 | 1 | 0 |
| b | 1 | 0 | 1 |
| c | 0 | 1 | 1 |

| Part | Value | Bits |
| --- | --- | --- |
| \|V\| | δ(4) | `01100` |
| \|E\| + 1 | δ(4) | `01100` |
| I⁺ count | k = 6 ones, n = 3 columns: δ(6 − 3 + 1) = δ(4) | `01100` |
| I⁺ ones | cells {0, 4, 6, 8, 10, 11} have rank 434 among the C(12, 6) = 924 subsets: 434 in ⌈lg 924⌉ = 10 bits | `0110110010` |

The codeword is `01100 01100 01100 0110110010`, 25 bits. Its theoretical length
is 15 + lg 924 ≈ 24.852 bits.

## Codewords of the example graphs

Each example graph from [Graph types](graph-types.md) in its minimal type, under
the default configuration, with spaces between the parts:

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

In `labeled-mixed` the directed edges' labels take no bits, because their
alphabet has one label. In `multi-labeled-path` the label part is δ(2), since
the largest set has 2 labels (b = 1), then for each vertex its set size minus 1
in 1 bit and its set's rank among the subsets of {A, B} of that size.

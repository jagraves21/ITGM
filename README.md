# ITGM: Information-Theoretic Graph Mining

ITGM is a library and set of tools for mining graphs with the Minimum Description Length (MDL) principle. It implements prefix-free codes for a whole hierarchy of graph types, from simple graphs to multi-labeled mixed multi-hypergraphs. It then uses them to find the substructure that best compresses a graph dataset.

> **Status:** early development. Nothing is usable yet; see [Roadmap](#roadmap) for progress.

## Graph Types

ITGM supports a general graph model that combines several independent graph properties. Graphs may vary along the following dimensions:

- **Labeling:** Graphs may be unlabeled, labeled (one label per vertex or edge), or multi-labeled (a set of labels per vertex or edge).
- **Directionality:** Graphs may be undirected, directed, or mixed (containing both directed and undirected edges).
- **Edge Arity:** Edges may join exactly two vertices (graphs) or any non-empty set of vertices (hypergraphs).
- **Edge Multiplicity:** Graphs may be simple (at most one edge per set of endpoints) or multi (parallel edges allowed).
- **Self-Loops:** Graphs may allow or forbid self-loops (edges connecting a vertex to itself). In a hypergraph, a self-loop is simply a hyperedge containing a single vertex.

These properties are independent and can be combined to describe a wide range of graph types. ITGM's general graph type is a **multi-labeled mixed multi-hypergraph**, which accommodates all of these features. Other graph types are represented as validated restrictions of this general type.

## Features (Planned)

- One general graph type, a multi-labeled mixed multi-hypergraph, with every other graph type as a validated restriction of it.
- Concrete codewords: encode a graph to a bit string and decode it back.
- Exact (integer) and theoretical (real-valued) codeword lengths for fast scoring.
- Lossless compression of a graph by instances of a pattern, and the MDL score $L(H) + L(D|H)$.
- An MDL-based subgraph miner with step-by-step control and user hooks between iterations.
- Converters to and from common graph formats and networkx.
- A C++ backend with Python bindings, plus a pure-Python fallback.

A key property of the codes is that viewing a graph as a more general type changes its codeword length by at most a constant. The best pattern under MDL is therefore the same whichever graph type the data is viewed as.

## Usage

Every graph is an immutable `Graph`, built with a `GraphBuilder`. Vertices are
`0 .. n-1`; edges are undirected vertex sets or directed (tail, head) pairs of
vertex sets; labels are small integers, with optional names in a `LabelMap`.

```python
from itgm import Dataset, GraphBuilder, LabelMap, LabelMaps

b = GraphBuilder()
c, h1, h2 = b.add_vertex(0), b.add_vertex(1), b.add_vertex(1)
b.add_edge([c, h1])
b.add_edge([c, h2])
g = b.build()

g.minimal_type()  # simple, undirected, vertices single-labeled, edges unlabeled
data = Dataset(g, LabelMaps(vertex=LabelMap(["C", "H"])))
```

### Graph types

A `GraphType` describes a restriction of the general graph with seven flags
(directedness, hyperedges, multi-edges, loops, and a labeling of none, single or
multi for vertices, undirected edges and directed edges). `g.validate(t)` checks
a graph against a type, and `g.as_type(t)` views it as a more general one.

### Files and converters

`itgm.io` reads and writes graphs. The native format is a line-based text file
(`.itgm`) holding integer labels; the names behind them live in a separate label
map file (`.labels`).

`mol.itgm`, the graph built above:

```text
itgm graph 1
alphabets 2 0 0
graph 3
v 0 0
v 1 1
v 2 1
u 0 1
u 0 2
```

`mol.labels`:

```text
itgm labels 1
[vertex]
0 C
1 H
```

```python
from itgm.io import read_dataset, write_dataset

write_dataset(data, "mol.itgm", labels="mol.labels")
data = read_dataset("mol.itgm", labels="mol.labels")
```

In the graph file, `v <i> <labels...>` gives a vertex's labels,
`u <vertices...> [: <labels...>]` is an undirected (hyper)edge and
`d <tail...> -> <head...> [: <labels...>]` a directed one. A file starting with
`itgm dataset 1` holds several `graph` blocks.

| Format | Read | Write |
| --- | --- | --- |
| networkx `Graph`, `DiGraph`, `MultiGraph`, `MultiDiGraph` | `from_networkx` | `to_networkx` |
| SUBDUE `.g` | `read_subdue` | `write_subdue` |
| gSpan / FSG transactions | `read_gspan` | `write_gspan` |
| Edge lists (SNAP, KONECT) | `read_edgelist` | `write_edgelist` |
| TU Dortmund datasets (MUTAG, PROTEINS, ...) | `read_tudataset` | |

The networkx converters need `pip install "itgm[networkx] @ git+https://github.com/jagraves21/ITGM.git"`.
Formats that networkx reads, such as GraphML, GML and Pajek, go through it:

```python
import networkx as nx
from itgm.io import from_networkx

data = from_networkx(nx.read_graphml("graph.graphml"), vertex_label="type")
```

Readers number label names in order of first appearance and return them in the
dataset's label maps. Malformed files raise `itgm.FormatError`, naming the file
and line.

### Codes

`itgm.codes` gives every graph type the incidence-matrix code from the
dissertation: concrete codewords, a decoder, and exact or theoretical codeword
lengths. Lengths depend only on counts, so they are cheap and need no canonical
form.

```python
from itgm import GraphBuilder
from itgm.codes import GraphCode, length

b = GraphBuilder()
b.add_vertices(4)
for u, v in [(0, 1), (1, 2), (2, 3)]:
	b.add_edge([u, v])
g = b.build()

code = GraphCode(g.minimal_type(), g.alphabets)
bits = code.encode(g)  # Bits; str(bits) is the codeword
code.decode(bits)  # the graph back, in canonical order
code.length(g)  # 25 (exact bits)
length(g, theoretical=True)  # 24.85 (lg N instead of ceil(lg N))
```

The codeword of a graph of type `t` is
`δ(|V|) [δ(|E|+1)] [δ(|A|+1)] Γ(I⁺) [Γ(I⁻)] [labels]`, with the bracketed
parts present according to `t`'s directedness and labelings. Integers are sent
in Elias δ by default; the dissertation uses Elias γ. Viewing a graph as
a more general type adds a constant number of bits (`view_offset(t1, t2)`), so
the best pattern under MDL does not depend on the view.

`CodeConfig` holds the choices that can be swapped:

| Setting | Options |
| --- | --- |
| `integer_code` (how every integer is sent: vertex and edge counts, Γ's count, label-set bounds) | `EliasDelta()` (default); `EliasGamma()`, as in the dissertation; `EliasOmega()` |
| `count_code` (which integer Γ sends for the number of 1s, k) | `KMinusNPlus1()` sends k − n + 1 (default); `K()` sends k; `KPlus1()` sends k + 1 |
| `canonical_form` (the vertex and edge order of a codeword) | `"refined"`, a fast nauty-style search (default); `"lexmin"`, the dissertation's smallest incidence matrix, which reproduces its examples but is only practical on small graphs |

Elias δ takes ⌊lg n⌋ + 2⌊lg(⌊lg n⌋ + 1)⌋ + 1 bits, close to the ideal lg n,
where γ takes 2⌊lg n⌋ + 1. It is at most one bit longer than γ (for n = 2, 3
and 8 to 15) and shorter from n = 32 on, so it costs small patterns almost
nothing and saves bits on large data. ω is shorter than δ only for numbers far
beyond any graph's size. All three send 1 in one bit, so the view offsets are
the same under each.

Matrix ranks use the lexicographic order of the set of positions of the 1s, as
in the dissertation. `is_isomorphic(g, h)` and `canonical_graph(g)` reuse the
canonical form.

### Worked examples from the thesis

The worked examples of Chapters 3 and 6 of the dissertation are tests in
`tests/itgm/codes/`, corrected as follows:

- The count code sends k as γ(k − n + 1) everywhere. The thesis used γ(k + 1)
  in Chapter 3 and γ(k) in Chapter 6. Γ_{m,n} then needs a 1 in every column,
  which every incidence matrix has.
- The canonical form is the smallest incidence matrix (`"lexmin"`). The library's
  faster default, `"refined"`, gives codewords of the same length.
- An unlabeled graph viewed as multi-labeled costs 3 more bits (γ(1) for each
  labeled part), not 0; viewed as labeled it costs 0.

The mixed graph of Chapter 6, with undirected edges ab, bc, cd and arcs (a, d),
(c, a), (d, b):

```python
from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.codes import CodeConfig, EliasGamma, encode, length

a, b, c, d = range(4)
undirected = [UndirectedEdge(s) for s in ({a, b}, {b, c}, {c, d})]
directed = [DirectedEdge(t, h) for t, h in ((a, d), (c, a), (d, b))]
g = Graph(4, undirected + directed)
thesis = CodeConfig(canonical_form="lexmin", integer_code=EliasGamma())
str(encode(g, config=thesis))
# γ(4) γ(4) γ(4)  Γ(I⁺) = γ(4) 011101001011010010101  Γ(I⁻) = γ(1) 00100011
length(g, config=thesis)  # 50
length(g)  # 50 with Elias δ too: every integer here is 1 or 4
```

Each example's codeword under the corrected thesis code (Elias γ, `"lexmin"`),
with Γ in brackets (count, then rank):

| Example | Codeword | Bits |
| --- | --- | --- |
| Simple graph | `00100 00100 [00100 1100101010]` | 25 |
| Directed graph | `00100 00100 [1 10111111] [1 00100001]` | 28 |
| Mixed graph | `00100 00100 00100 [00100 011101001011010010101] [1 00100011]` | 50 |
| Hypergraph | `00110 00101 [00110 100010010100101110000]` | 36 |
| Multigraph | `00100 00101 [00101 10111111101111]` | 29 |
| Labeled mixed graph | mixed graph, then `1001 100` | 57 |
| Labeled simple graph | simple graph, then `0110 100` | 32 |
| Chapter 3 Γ example | `00100 011 [010 011100000]` | 20 |

`CodeConfig(K(), "lexmin", EliasGamma())` reproduces the codewords as the thesis
prints them.

## Installation

ITGM is installed directly from GitHub:

```bash
pip install git+https://github.com/jagraves21/ITGM.git
```

During installation pip tries to compile the C++ extension (C++17: GCC 8+, Clang 7+ or
Visual Studio 2019+). If that fails, ITGM installs anyway and uses its pure-Python
backend, which is slower.

```python
import itgm

print(itgm.backend)  # "cpp" or "python"
```

| Environment variable | Effect |
| --- | --- |
| `ITGM_FORCE_PURE=1` | Skip the C++ extension and use the pure-Python backend (no warning). |
| `ITGM_REQUIRE_CPP=1` | Fail instead of falling back if the C++ extension cannot be built or loaded. |

Requires Python 3.11 or later.

## Development

```bash
git clone https://github.com/jagraves21/ITGM.git
cd ITGM
pip install -e ".[dev]"  # editable install + pytest, hypothesis, networkx, ruff, clang-format
pytest                   # fast tests, run against both backends
pytest -m slow           # only the expensive tests
```

The C++ library can also be built and tested on its own with CMake:

```bash
cmake -S cpp -B build
cmake --build build
ctest --test-dir build --output-on-failure
```

Layout and conventions:

| Path | Contents |
| --- | --- |
| `src/itgm/` | Python package: one subpackage per area, re-exported from `itgm` |
| `src/itgm/graphs/` | graph data structures: edges, `Graph`, `GraphBuilder`, `GraphType`, labels, `Dataset` |
| `src/itgm/io/` | file formats and converters: `.itgm`, `.labels`, networkx, SUBDUE, gSpan, edge lists, TU Dortmund |
| `src/itgm/codes/` | codes: bit I/O, Elias γ, δ and ω, subsets, the matrix code Γ, graph codes, canonical forms |
| `src/itgm/_pure/` | pure-Python backend |
| `cpp/include/itgm/`, `cpp/src/itgm/` | C++ library (headers and sources) |
| `bindings/` | pybind11 module `itgm._core` exposing the C++ library to Python |
| `tests/` | pytest tests, mirroring `src/` (`foo.py` is tested by `test_foo.py`) |
| `cpp/tests/` | C++ tests (doctest), mirroring `cpp/src/` |
| `tests/strategies.py` | hypothesis strategies (such as random graphs) shared by the tests |
| `tests/vectors/` | JSON test vectors shared by the Python and C++ tests |
| `benchmarks/` | timing scripts, not run by pytest |

- Indentation uses tabs and lines are at most 88 columns (a tab counts as 4), in
  Python and C++. Run `ruff format .`, `ruff check .` and `clang-format -i` on C++
  files before committing; CI checks all three.
- Every folder under `tests/` has an `__init__.py`.
- Code is grouped into subpackages by area (`itgm.graphs`, `itgm.io` and
  `itgm.codes` now; later `itgm.compression`, `itgm.mining`, `itgm.cli`), never
  flat modules in `src/itgm/`.
- New functionality is written in pure Python first, then ported to C++, then bound
  to Python; both backends must pass the same tests.

## Roadmap

| Phase | Description | Status |
| --- | --- | --- |
| 0 | Setup: Build System, Compile-or-Fallback, Test Harness | Done |
| 1 | Graph Data Structures | Done |
| 2 | File Formats (Graphs and Label Maps) and Converters, Including NetworkX | Done |
| 3 | Codes: Coding Primitives, Incidence-Matrix Codes, Canonical Form, Encoder and Decoder | Done |
| 4 | Errata A: Worked Examples from Chapters 3 and 6 | Done |
| 5 | Python Command-Line Tools: Convert, Encode, Decode, Codeword Lengths | Planned |
| 6 | C++ Port of Phases 1–5 (Library and Command-Line Tools) | Planned |
| 7 | Python Bindings for the C++ Library | Planned |
| 8 | Lossless Compression, Decompression and L(D\|H) | Planned |
| 9 | Disjoint Instance Selection | Planned |
| 10 | Errata B: Worked Examples from Chapter 7 | Planned |
| 11 | Python Tools for Compression and Scoring | Planned |
| 12 | C++ Port of Phases 8–11 | Planned |
| 13 | Python Bindings for Phase 12 | Planned |
| 14 | Base MDL Miner (Level-Wise Search with Hooks) | Planned |
| 15 | Miner C++ Port and Bindings | Planned |
| 16 | Miner Extensions: Hooks, DFS, Beam Search, Branch and Bound | Planned |
| 17 | Instance Finding for Given Patterns and Seeded Mining | Planned |
| 18 | Transaction Setting (Collections of Graphs) | Planned |
| 19 | SUBDUE Codes and Errata C | To Be Planned |

## Background

ITGM is based on the dissertation *Novel Encodings for use with the Minimum Description Length Principle for Subgraph Mining* by Jeffrey A. Graves (Tennessee Technological University, 2022). It builds on the MDL heuristic used in the SUBDUE graph mining system and replaces SUBDUE's adjacency-matrix encoding with incidence-matrix codes that are well-defined, prefix-free and cheap to measure.

## License

ITGM is distributed under the [MIT License](LICENSE).

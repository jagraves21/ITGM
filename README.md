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

## Documentation

The [documentation](docs/) has two parts. The guide shows how to use the library and the
tools; the theory explains the codes, for anyone interested, and is not needed to
use them.

**Guide**

- [Using ITGM in Python](docs/guide/python.md): graphs, graph types, getting, measuring and decoding codewords, and finding a pattern's instances and compressing a graph by them.
- [Using ITGM in C++](docs/guide/cpp.md): building and installing the C++ library and tools, and using the library from C++.
- [Command-line tools](docs/guide/command-line.md): `itgm convert`, `info`, `encode`, `length` and `decode`, and `score`, `compress`, `decompress` and `instances` for compressing a graph or a collection of graphs by a pattern.
- [Finding patterns](docs/guide/mining.md): `itgm mine` and `itgm results`, and the same in Python, for finding the patterns that compress a graph best and saving them, beam, best-first, depth-first and random searches, starting from patterns of your own, and ranking, filtering and watching the search with your own functions.
- [File formats](docs/guide/file-formats.md): the `.itgm`, `.labels` and `.instances` files, the miner's results folders, the example graphs, and the converters.

**Theory**

- [Graph types](docs/theory/graph-types.md): simple graphs, self-loops, multigraphs, directed and mixed graphs, hypergraphs, labels, and the example graphs.
- [How graphs are encoded](docs/theory/encoding.md): the integer, subset and matrix codes, the graph code, codeword lengths, views and canonical forms, with the example graphs' codewords.
- [Graph compression](docs/theory/compression.md): collapsing, non-collapsing and lossless compression by a pattern's instances, attachments versus port labels, $L(D \mid H)$, the weaknesses and biases of the lossy modes, finding every instance of a pattern once, choosing which non-overlapping instances to use, and compressing a collection of graphs, of which only some have the pattern.
- [Mining](docs/theory/mining.md): how the miner builds every pattern, five ways to recognize a pattern built before, with proofs, and how they compare.
- [Anomalies](docs/theory/anomalies.md): places that almost have the best pattern, and extra parts at those that do, with their costs and scores, after the GBAD method of Eberle and Holder.

## Features (Planned)

- One general graph type, a multi-labeled mixed multi-hypergraph, with every other graph type as a validated restriction of it.
- Concrete codewords: encode a graph to a bit string and decode it back.
- Exact (integer) and theoretical (real-valued) codeword lengths for fast scoring.
- Collapsing, non-collapsing and lossless compression (with attachments or port labels) of a graph by instances of a pattern, decompression, and the MDL score $L(H) + L(D \mid H)$.
- Finding every instance of a pattern in a graph of any type.
- Choosing non-overlapping instances of a pattern that make $L(D \mid H)$ shortest, with fast heuristics or an exact search.
- Scoring a pattern in a collection of graphs, of any mix of types, and compressing only the graphs that it makes shorter.
- An MDL-based subgraph miner that finds the patterns with the smallest $L(H) + L(D \mid H)$ in a graph of any type or a collection of graphs, in memory or on disk, with step-by-step control, and your own functions to rank and filter patterns and to watch or stop the search. Beam, best-first, depth-first and random searches reach larger patterns by extending only some patterns, or the best ones first, and any search can start from patterns of your own. In the libraries, a branch and bound search finds the best patterns up to a small size without scoring all of them.
- Converters to and from common graph formats and networkx.
- A C++ backend with Python bindings, plus a pure-Python fallback.

A key property of the codes is that viewing a graph as a more general type changes its codeword length by at most a constant. The best pattern under MDL is therefore the same whichever graph type the data is viewed as (except with collapsing compression, which drops what the type forbids).

## Usage

Every graph is an immutable `Graph`, built with a `GraphBuilder`. `itgm.codes`
gives every graph type a code: concrete codewords, a decoder, and exact or
theoretical codeword lengths.

```python
from itgm import GraphBuilder
from itgm.codes import GraphCode

b = GraphBuilder()
b.add_vertices(6)
for u, v in [(0, 1), (1, 2), (1, 3), (2, 3), (4, 5)]:
	b.add_edge([u, v])
g = b.build()

code = GraphCode(g.minimal_type(), g.alphabets)
bits = code.encode(g)  # Bits; str(bits) is "0111001110011100100001000010110110111101"
code.decode(bits)  # the graph back, in canonical order
code.length(g)  # 40 (exact bits)
code.length(g, theoretical=True)  # 39.84 (lg N instead of ceil(lg N))
```

The `itgm` command does the same from the shell, and converts between graph
formats:

```bash
itgm encode docs/examples/graph/graph.itgm  # 0111001110011100100001000010110110111101
itgm length docs/examples/graph/graph.itgm  # exact 40, theoretical 39.841
itgm decode 0111001110011100100001000010110110111101 --alphabets 0,0,0 -o graph.itgm
itgm convert graph.g graph.itgm             # SUBDUE to ITGM, with graph.labels
```

`itgm score` tells how well a pattern compresses a data graph, $L(H) + L(D \mid H)$:

```console
$ itgm score docs/examples/compression-data/compression-data.itgm docs/examples/compression-pattern/compression-pattern.itgm
instances  2 of 3 (best set)
L(H)       51
L(D|H)     83
total      134
L(D)       201
ratio      0.667
```

`itgm mine` finds the patterns that compress a graph best:

```console
$ itgm mine docs/examples/toy-labeled-graph/toy-labeled-graph.itgm --max-size 3 --top 3
L(D) = 583
rank  pattern  size  instances  L(H)  L(D|H)  total  saved
1     48       3     10         43    441     484    99
2     71       3     3          43    448     491    92
3     24       2     4          29    481     510    73
searched up to size 3: it reached max_size 3
```

A separate command, `itgad`, takes the best pattern of a saved search as what is normal, and
finds the places that almost follow it:

```bash
itgm mine docs/examples/orders/orders.itgm --output results
itgad results
```

See [Using ITGM in Python](docs/guide/python.md),
[Command-line tools](docs/guide/command-line.md),
[Finding patterns](docs/guide/mining.md),
[Finding anomalies](docs/guide/anomalies.md) and
[File formats](docs/guide/file-formats.md) for more.

## Installation

ITGM is installed directly from GitHub:

```bash
pip install git+https://github.com/jagraves21/ITGM.git
```

During installation pip tries to compile the C++ extension (C++17: GCC 8+, Clang 7+ or
Visual Studio 2019+; on macOS, 10.15 or later). If that fails, ITGM installs anyway and uses its pure-Python
backend, which is slower. With the extension, the canonical form, encoding,
decoding, codeword lengths, $L(D \mid H)$, finding and choosing a pattern's
instances, and the search for patterns run in C++ behind the same Python API; see
[Backends](docs/guide/python.md#backends).

```python
import itgm

print(itgm.backend)  # "cpp" or "python"
```

| Environment Variable | Effect |
| --- | --- |
| `ITGM_FORCE_PURE=1` | Skip the C++ extension and use the pure-Python backend (no warning). |
| `ITGM_REQUIRE_CPP=1` | Fail instead of falling back if the C++ extension cannot be built or loaded. |
| `ITGM_WARNINGS_AS_ERRORS=1` | Fail on compiler warnings when building the C++ extension. The CMake build does by default. |

Requires Python 3.11 or later.

The C++ library and C++ versions of the command-line tools build on their own with
CMake, without Python; see [Using ITGM in C++](docs/guide/cpp.md):

```bash
cmake -S cpp -B build && cmake --build build
cmake --install build --prefix ~/.local
```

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

`python -m tests.vectors.make_vectors` rewrites the JSON test vectors that both
test suites read, after a deliberate change to what the Python code computes.

Layout and conventions:

| Path | Contents |
| --- | --- |
| `src/itgm/` | Python package: one subpackage per area, re-exported from `itgm` |
| `src/itgm/graphs/` | graph data structures: edges, `Graph`, `GraphBuilder`, `GraphType`, labels, `Dataset` |
| `src/itgm/io/` | file formats and converters: `.itgm`, `.labels`, `.instances`, networkx, SUBDUE, gSpan, edge lists, TU Dortmund |
| `src/itgm/codes/` | codes: bit I/O, Elias $\gamma$, $\delta$ and $\omega$, subsets, the matrix code $\Gamma$, graph codes, canonical forms |
| `src/itgm/compression/` | compression by a pattern's instances: `Instance`, the compression modes, decompression, $L(D \mid H)$, the MDL score, finding and choosing instances, and the same for collections of graphs |
| `src/itgm/mining/` | the pattern miner: extending patterns with all their instances, automorphisms, recognizing duplicates, scoring, the user's own functions, and saving and resuming a search |
| `src/itgm/cli/` | command-line tools: `itgm` and one module per subcommand |
| `src/itgm/_pure/`, `src/itgm/_cpp/` | the two backends behind the API: pure Python, and the C++ extension `itgm._core` |
| `src/itgad/` | a separate Python package that looks for anomalies with `itgm`'s patterns: near matches, extra parts, their changes, costs and scores, and the command `itgad` |
| `cpp/include/itgm/`, `cpp/src/itgm/` | C++ library (headers and sources), with the same areas as `src/itgm/` |
| `cpp/include/itgad/`, `cpp/src/itgad/` | C++ library of `itgad`, with its own namespace |
| `cpp/tools/` | C++ command-line tools: `itgm`, `itgm-<command>` and `itgad` |
| `cpp/benchmarks/` | C++ benchmark runners (see `benchmarks/`) |
| `bindings/` | pybind11 modules `itgm._core` and `itgad._core` exposing the C++ libraries to Python |
| `tests/` | pytest tests, mirroring `src/` (`foo.py` is tested by `test_foo.py`); `tests/docs/` checks the documents and runs the guide's examples |
| `cpp/tests/` | C++ tests (doctest), mirroring `cpp/src/` and `cpp/tools/`; they also build and run the C++ examples in `docs/guide/cpp/` |
| `tests/strategies.py` | hypothesis strategies (such as random graphs) shared by the tests |
| `tests/vectors/` | JSON test vectors shared by the Python and C++ tests |
| `docs/` | documentation: `guide/` for using ITGM, `theory/` for the codes and compression, `examples/` for the example graphs and their pictures |
| `benchmarks/` | benchmark graphs and timing scripts for both languages, not run by pytest |

- Indentation uses tabs and lines are at most 88 columns (a tab counts as 4), in
  Python and C++. Run `ruff format .`, `ruff check .` and `clang-format -i` on C++
  files before committing; CI checks all three.
- Every folder under `tests/` has an `__init__.py`.
- Code is grouped into subpackages by area (`itgm.graphs`, `itgm.io`,
  `itgm.codes`, `itgm.compression`, `itgm.mining` and `itgm.cli`), never flat
  modules in `src/itgm/`.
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
| 5 | Python Command-Line Tools: Convert, Encode, Decode, Codeword Lengths | Done |
| 6 | C++ Port of Phases 1–5 (Library and Command-Line Tools) | Done |
| 7 | Python Bindings for the C++ Library | Done |
| 8 | Lossless Compression, Decompression and $L(D \mid H)$ | Done |
| 9 | Disjoint Instance Selection | Done |
| 10 | Errata B: Worked Examples from Chapter 7 | Done |
| 11 | Python Tools for Compression and Scoring, and Instance Finding | Done |
| 12 | C++ Port of Phases 8–11 | Done |
| 13 | Python Bindings for Phase 12 | Done |
| 14 | Base MDL Miner: Breadth-First Search in Memory or on Disk, in Python | Done |
| 15 | Miner Hooks: Rank, Filter and Watch the Search with Your Own Functions | Done |
| 16 | Miner C++ Port and Bindings | Done |
| 17 | More Search Algorithms: DFS, Beam, Best-First, Random Sampling | Done |
| 18 | Seeded Mining and Faster Instance Finding | Done |
| 19 | Transaction Setting (Collections of Graphs) | Done |
| 20 | Graph-Based Anomaly Detection (GBAD) with the New Codes | Done |
| 21 | [Branch and Bound](docs/theory/mining.md#branch-and-bound) for Small Size Limits, in the Libraries | Done |
| 22 | SUBDUE Codes and Errata C | To Be Planned |

## Background

ITGM is based on the dissertation *Novel Encodings for use with the Minimum Description Length Principle for Subgraph Mining* by Jeffrey A. Graves (Tennessee Technological University, 2022). It builds on the MDL heuristic used in the SUBDUE graph mining system and replaces SUBDUE's adjacency-matrix encoding with incidence-matrix codes that are well-defined, prefix-free and cheap to measure.

`itgad`, the anomaly detection, follows GBAD (Graph-Based Anomaly Detection), a method by William Eberle and Lawrence Holder: [Anomaly Detection in Data Represented as Graphs](https://eecs.wsu.edu/~holder/pubs/EberleIDA07.pdf), *Intelligent Data Analysis* 11(6), 2007. It is an independent implementation, not their software; [Anomalies](docs/theory/anomalies.md) says what it adds.

## License

ITGM is distributed under the [MIT License](LICENSE).

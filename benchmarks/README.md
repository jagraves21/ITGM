# Benchmarks

Timing scripts for the graph codes, in Python and in C++, on the same seeded
graphs, and for compression, finding and selecting instances. They are **not**
run by pytest; CI only checks that they run on the smallest graphs.

## The Graphs

`make_graphs.py` writes seeded random graphs to `benchmarks/graphs/` (ignored by
git), one `.itgm` file per family, size and average degree, named
`<family>-n<vertices>-d<degree>.itgm`. A graph with $n$ vertices and average
degree $d$ has $nd/2$ edges.

| Family | Graphs |
| --- | --- |
| `simple` | undirected simple graphs |
| `directed` | directed graphs without parallel arcs or loops |
| `multigraph` | mixed multigraphs with loops, half the edges directed |
| `hypergraph` | undirected hypergraphs with edges of 2 to 4 vertices and one of 4 labels on each vertex |
| `general` | mixed multi-hypergraphs with loops and 1 to 3 of 8 labels on every vertex and edge |

The sizes are 10, 100 and 1,000 vertices (`--sizes` picks others) and the
average degrees 2 and 8.

## Running

```bash
python benchmarks/make_graphs.py
ITGM_FORCE_PURE=1 python benchmarks/bench_codes.py --out python.csv
python benchmarks/bench_codes.py --out python-cpp.csv           # the C++ backend
build/benchmarks/itgm-bench-codes benchmarks/graphs > cpp.csv   # after building cpp/
python benchmarks/bench_codes.py --summary python.csv python-cpp.csv cpp.csv
```

The runners time five operations on each graph, under its minimal type and the
default code settings: `length` (the exact codeword length), `theoretical` (the
theoretical length), `canonical` (the refined canonical form), `encode` and
`decode`. Each time is the median of `--repeat` runs (default 5); an operation
whose first run takes longer than `--max-seconds` (default 10) is timed once.
`--max-vertices N` skips the larger graphs.

The Python script times the Python API on whichever backend is active: its rows
are labeled `python` on the pure-Python backend (`ITGM_FORCE_PURE=1`) and
`python+cpp` on the C++ backend. Each of its runs starts from a fresh graph, so
the `python+cpp` times include copying the graph to C++. The C++ runner's rows
are labeled `cpp`.

The CSV columns are `backend, operation, family, vertices, edges, seconds`.
`--summary` prints one Markdown table per operation with the time of each
backend and its speed-up over pure Python.

## What to Expect

From a run in December 2026 on one Linux machine, on the graphs with 1,000
vertices:

| Operation | Python API on C++ vs pure Python | C++ library vs pure Python |
| --- | --- | --- |
| canonical form | 2 to 24 times faster | 8 to 29 times faster |
| encode | 2 to 15 times faster | 2 to 15 times faster |
| decode | 11 to 28 times faster | 11 to 28 times faster |
| length | the same (see below) | 4 to 30 times faster |

Through Python, copying a graph to C++ takes longer than one codeword length, so
the first length of a graph is found in Python; from the second length of the
same graph on, the C++ copy is made and kept, and a length takes tens of
microseconds instead of milliseconds. Each timed run here starts from a fresh
graph, so it shows the first-call cost.

The refined canonical form takes at most about 0.03 seconds through Python on
these graphs (0.4 seconds in pure Python). On graphs with thousands of edges,
encoding and decoding spend nearly all their time ranking and unranking one
large subset (the 1s of the incidence matrix) with big integers: about 3 to 5
seconds in C++ for 4,000 edges, and 8 seconds to 2 minutes in pure Python.

## Compression

`bench_compression.py` times compression and $L(D \mid H)$ through Python. Each data
graph is a random simple graph with $n$ vertices and $2n$ edges, with $n / 20$
disjoint copies of a 5-vertex pattern (a 4-cycle with a pendant vertex) planted
in it; the sizes are 100, 1,000 and 10,000 vertices (`--sizes` picks others).
For each mode it times `compress` (building the compressed graph), `length`
(`compressed_length` with `check=False`, which only counts), `checked length`
(the same with the instances checked) and, for the lossless mode, `decompress`.

The C++ runner `itgm-bench-compression` times the same on the same graphs, which
`--write` saves:

```bash
ITGM_FORCE_PURE=1 python benchmarks/bench_compression.py --out python.csv
python benchmarks/bench_compression.py --out python-cpp.csv     # the C++ backend
python benchmarks/bench_compression.py --write benchmarks/graphs/planted
build/benchmarks/itgm-bench-compression > cpp.csv
python benchmarks/bench_compression.py --summary python.csv python-cpp.csv cpp.csv
```

From a run in December 2026 on one Linux machine, on the graph with 10,000 vertices
and 20,000 edges, a length takes:

| Mode | Pure Python | Python API on C++ | C++ library |
| --- | --- | --- | --- |
| collapsing | 0.051 s | 0.005 s | 0.008 s |
| non-collapsing | 0.043 s | 0.002 s | 0.002 s |
| lossless | 0.097 s | 0.004 s | 0.005 s |
| lossless-ports | 0.052 s | 0.006 s | 0.005 s |

Building graphs stays in Python on both backends, so `compress` and `decompress` take
the same there:

| Mode | compress, Python | compress, C++ library | decompress, Python | decompress, C++ library |
| --- | --- | --- | --- | --- |
| collapsing | 0.11 s | 0.019 s |  |  |
| non-collapsing | 0.10 s | 0.017 s |  |  |
| lossless | 0.14 s | 0.021 s | 0.13 s | 0.016 s |
| lossless-ports | 0.19 s | 0.026 s |  |  |

A length only counts what the compression changes: the data graph's counts are
found once and kept with the graph, and each length adjusts them for the edges
the instances touch, so scoring many patterns on one data graph costs little
more than the instances themselves.

## Instance Selection

`bench_selection.py` times `find_instances` and `select_instances` where choosing is
hard: on the same data graphs, with all their paths of 3 vertices as candidates, about
$8n$ of them, each overlapping dozens of others. It also prints how many instances each
method chooses and the lossless $L(D \mid H)$ they give, which are the same on both
backends. `itgm-bench-compression` times the same in the C++ library.

```bash
ITGM_FORCE_PURE=1 python benchmarks/bench_selection.py
python benchmarks/bench_selection.py  # the C++ backend
```

From single runs in December 2026 on one Linux machine:

| Vertices | Candidates | Task | Pure Python | Python API on C++ | Chosen | $L(D \mid H)$ |
| --- | --- | --- | --- | --- | --- | --- |
| 1,000 | 8,087 | find | 0.15 s | 0.022 s |  |  |
| 1,000 | 8,087 | no instances |  |  | 0 | 42,671 |
| 1,000 | 8,087 | greedy | 0.87 s | 0.071 s | 306 | 30,288 |
| 1,000 | 8,087 | swaps | 2.2 s | 0.17 s | 324 | 29,760 |
| 1,000 | 8,087 | auto | 3.0 s | 0.26 s | 324 | 29,760 |
| 10,000 | 81,849 | find | 2.3 s | 0.28 s |  |  |
| 10,000 | 81,849 | no instances |  |  | 0 | 559,264 |
| 10,000 | 81,849 | greedy | 16 s | 1.4 s | 3,088 | 393,919 |
| 10,000 | 81,849 | swaps | 32 s | 2.5 s | 3,235 | 387,688 |
| 10,000 | 81,849 | auto | 29 s | 3.2 s | 3,234 | 387,715 |

Here `auto` gives up on the exact search and returns what its `swaps` found, which at
10,000 vertices stops at its limit of 5,000,000 steps. Computing the
parts of the length that belong to each candidate takes most of the time of `greedy`.

## Duplicate Checks

`bench_mining.py` compares the five ways in which the miner can recognize a pattern that
it built before (see [Mining](../docs/theory/mining.md#recognizing-duplicates)). Every
search runs in a process of its own, in memory or with a results folder, scores with
`greedy`, and checks that all five find the same patterns, instances and scores:

```bash
python benchmarks/bench_mining.py --jobs 3 --out mining.csv  # about 15 minutes
python benchmarks/bench_mining.py --summary mining.csv
```

| Graph | Vertices | Edges | Labels on a vertex | Largest size | Patterns | Instances | Built | Duplicates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `karate` | 34 | 78 | 0 | 5 | 23 | 337,835 | 21 | 15 |
| `small-labeled` | 100 | 200 | 1 | 5 | 7,514 | 140,796 | 9,913 | 14,673 |
| `toy-labeled` | 32 | 36 | 1 | 13 | 1,993 | 16,090 | 24,772 | 11,971 |
| `toy-multi-labeled` | 8 | 12 | 4 | 9 | 643 | 2,775 | 27,340 | 3,417 |
| `large` | 3,000 | 4,000 | 0 | 4 | 9 | 216,060 | 7 | 1 |
| `large-labeled` | 5,000 | 10,000 | 1 | 3 | 272 | 270,598 | 261 | 231 |
| `large-multi-labeled` | 1,000 | 1,500 | 1 to 3 | 3 | 2,375 | 404,219 | 2,356 | 3,804 |
| `general` | 100 | 100 | 1 to 3 | 2 | 153 | 608 | 20,820 | 474 |

*Patterns* have two disjoint instances. *Built* counts the new patterns made by extending
another one, including those that are then dropped for having too few. *Duplicates* are the
extensions that a check had to recognize. All checks but `smallest` recognized every one
before collecting its instances. `toy-labeled` and `toy-multi-labeled` are searched until
nothing is left.

The tables hold medians of 3 runs in December 2026 on one Linux machine with 4 cores,
3 searches at a time, on the C++ backend. The canonical forms, isomorphism tests and
scoring run in C++, and the rest of the miner in Python. The time spent on the check, in
seconds, with everything in memory:

| Graph | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- |
| `karate` | 0.01 | 0.01 | 1.78 | 0.53 | 0.05 |
| `small-labeled` | 3.46 | 3.71 | 1.62 | 1.06 | 0.74 |
| `toy-labeled` | 5.50 | 4.57 | 0.83 | 1.40 | 1.72 |
| `toy-multi-labeled` | 2.32 | 1.45 | 0.34 | 0.90 | 1.22 |
| `large` | 0.00 | 0.00 | 0.47 | 0.26 | 0.05 |
| `large-labeled` | 0.07 | 0.07 | 0.73 | 0.38 | 0.07 |
| `large-multi-labeled` | 0.49 | 0.54 | 2.11 | 1.08 | 0.26 |
| `general` | 1.74 | 1.51 | 0.16 | 0.49 | 0.95 |

The most memory used during the search, in MB:

| Graph | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- |
| `karate` | 96 | 96 | 96 | 127 | 99 |
| `small-labeled` | 179 | 67 | 50 | 65 | 66 |
| `toy-labeled` | 145 | 67 | 10 | 18 | 26 |
| `toy-multi-labeled` | 73 | 39 | 4 | 6 | 17 |
| `large` | 126 | 126 | 126 | 157 | 128 |
| `large-labeled` | 30 | 29 | 29 | 73 | 29 |
| `large-multi-labeled` | 61 | 51 | 47 | 136 | 50 |
| `general` | 202 | 132 | 7 | 8 | 21 |

The whole search, in seconds. These vary much more from run to run, often by 20% to 40%,
so smaller differences say nothing:

| Graph | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- |
| `karate` | 11.9 | 10.8 | 12.7 | 13.4 | 10.9 |
| `small-labeled` | 10.6 | 9.5 | 7.4 | 7.0 | 6.6 |
| `toy-labeled` | 10.9 | 8.9 | 4.0 | 5.4 | 5.4 |
| `toy-multi-labeled` | 5.0 | 3.9 | 2.3 | 3.0 | 3.4 |
| `large` | 6.0 | 5.9 | 5.9 | 6.4 | 6.0 |
| `large-labeled` | 8.8 | 8.2 | 7.7 | 9.3 | 7.1 |
| `large-multi-labeled` | 12.0 | 10.5 | 12.5 | 12.4 | 11.1 |
| `general` | 4.0 | 3.6 | 1.5 | 1.9 | 2.5 |

With a results folder:

| Graph | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- |
| `karate` | 12.3 | 10.5 | 12.1 | 9.9 | 10.6 |
| `small-labeled` | 9.4 | 9.9 | 8.1 | 7.1 | 6.3 |
| `toy-labeled` | 10.9 | 9.4 | 4.9 | 5.1 | 6.3 |
| `toy-multi-labeled` | 5.0 | 4.2 | 2.4 | 2.6 | 3.0 |
| `large` | 5.7 | 5.9 | 6.1 | 6.6 | 6.4 |
| `large-labeled` | 8.1 | 7.7 | 8.8 | 9.0 | 8.2 |
| `large-multi-labeled` | 10.7 | 11.2 | 12.8 | 13.0 | 11.6 |
| `general` | 4.2 | 3.6 | 1.5 | 1.7 | 2.4 |

What is read and written does not depend on the check: at most 4 MB written and 25 MB
read here.

`--automorphisms canonical lookup` also compares the two sources of automorphisms. With
the `backward` check, finding them took these times, in seconds:

| Graph | `canonical` | `lookup` |
| --- | --- | --- |
| `small-labeled` | 0.19 | 0.47 |
| `toy-labeled` | 0.34 | 0.16 |
| `toy-multi-labeled` | 0.06 | 0.03 |
| `large-multi-labeled` | 0.02 | 0.16 |

In pure Python (`ITGM_FORCE_PURE=1`), `canonical` falls further behind when there are many
patterns, since its canonical forms are no longer found in C++. The check took:

| Graph | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- |
| `toy-labeled` | 10.72 | 8.45 | 1.14 | 1.48 | 1.94 |
| `toy-multi-labeled` | 4.43 | 2.07 | 0.39 | 0.83 | 1.24 |
| `general` | 3.28 | 1.46 | 0.15 | 0.49 | 0.87 |

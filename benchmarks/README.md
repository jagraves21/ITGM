# Benchmarks

Timing scripts for the graph codes, in Python and in C++, on the same seeded
graphs, and for compression, finding and selecting instances, mining, and finding
anomalies. They are **not** run by pytest; CI only checks that they run on the smallest
graphs.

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

## Finding Instances

`bench_finding.py` times `find_instances` on patterns of different shapes in graphs of
different types. The path has 5 vertices, the star 5 leaves, and `grown-4` is a pattern
of 4 edges cut out of the data graph itself.

```bash
ITGM_FORCE_PURE=1 python benchmarks/bench_finding.py
python benchmarks/bench_finding.py  # the C++ backend
```

From a run in December 2026 on one Linux machine, in seconds. *Before* is the first
version of the finder, which neither skipped the [equivalent
ways](../docs/theory/compression.md#finding-the-instances) to lay a symmetric pattern
nor looked at the kinds of edges before trying a vertex:

| Graph | Pattern | Instances | Python, Before | Python | C++, Before | C++ |
| --- | --- | --- | --- | --- | --- | --- |
| `simple` | `path-5` | 125,986 | 3.7 | 0.67 | 0.63 | 0.22 |
| `simple` | `square` | 23 | 0.079 | 0.045 | 0.0074 | 0.0016 |
| `simple` | `star-5` | 7,131 | 10 | 0.1 | 0.83 | 0.008 |
| `dense` | `square` | 18,674 | 1.7 | 0.13 | 0.19 | 0.023 |
| `dense` | `clique-4` | 268 | 0.14 | 0.021 | 0.016 | 0.0018 |
| `labeled` | `grown-1` | 449 | 0.068 | 0.035 | 0.0062 | 0.0017 |
| `labeled` | `grown-4` | 40 | 0.051 | 0.045 | 0.0066 | 0.002 |
| `labeled` | `grown-8` | 1 | 0.087 | 0.043 | 0.0064 | 0.0018 |
| `directed` | `grown-3` | 3,933 | 0.12 | 0.052 | 0.014 | 0.0057 |
| `directed` | `grown-6` | 33,141 | 1.5 | 0.19 | 0.16 | 0.052 |
| `multigraph` | `grown-3` | 1,946 | 0.067 | 0.032 | 0.007 | 0.0036 |
| `multigraph` | `grown-6` | 17,522 | 0.57 | 0.12 | 0.065 | 0.024 |
| `hypergraph` | `grown-2` | 54 | 0.026 | 0.055 | 0.0054 | 0.0045 |
| `hypergraph` | `grown-6` | 3 | 0.03 | 0.043 | 0.0057 | 0.0034 |
| `general` | `grown-1` | 2 | 0.0052 | 0.016 | 0.00081 | 0.001 |
| `general` | `grown-4` | 1 | 0.0065 | 0.0087 | 0.001 | 0.001 |

The C++ times are those of the Python API. The gain is largest for symmetric patterns: a
star with 5 equal leaves can be laid over each of its instances in 120 ways, of which
only one is now tried. In the small cases at the bottom, looking through the data graph
once takes most of the time, so there is little to gain, and with hyperedges pure Python
even loses a few hundredths of a second.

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
it built before, and `auto`, which picks between two of them (see
[Mining](../docs/theory/mining.md#recognizing-duplicates)). Every search runs in a process
of its own, in memory or with a results folder, scores with `greedy`, and checks that all
of them find the same patterns, instances and scores:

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

*Patterns* have two disjoint instances. *Built* counts the new patterns made by
extending another one, including those that are then dropped for having too few.
*Duplicates* are the extensions that a check had to recognize. Before collecting the
instances, `smallest` recognizes none of them, `auto` recognized 4% to 100%, and the
other checks all of them. `toy-labeled` and `toy-multi-labeled` are searched until
nothing is left.

The tables hold medians of 3 runs in December 2026 on one Linux machine with 4 cores,
3 searches at a time, on the C++ backend. To measure the parts of the search, the
benchmark always uses the one in Python; the canonical forms, isomorphism tests and
scoring run in C++. The time spent on the check, in
seconds, with everything in memory:

| Graph | `auto` | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- | --- |
| `karate` | 0.03 | 0.01 | 0.00 | 1.21 | 0.38 | 0.04 |
| `small-labeled` | 0.67 | 2.53 | 3.15 | 1.11 | 0.70 | 0.60 |
| `toy-labeled` | 0.86 | 4.56 | 3.38 | 0.88 | 1.06 | 1.41 |
| `toy-multi-labeled` | 0.43 | 1.66 | 1.06 | 0.25 | 0.54 | 0.97 |
| `large` | 0.05 | 0.00 | 0.00 | 0.55 | 0.25 | 0.05 |
| `large-labeled` | 0.06 | 0.05 | 0.05 | 0.53 | 0.27 | 0.06 |
| `large-multi-labeled` | 0.23 | 0.40 | 0.44 | 1.81 | 0.90 | 0.21 |
| `general` | 0.17 | 1.38 | 1.24 | 0.11 | 0.39 | 0.73 |

The most memory used during the search, in MB:

| Graph | `auto` | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- | --- |
| `karate` | 99 | 96 | 96 | 96 | 127 | 99 |
| `small-labeled` | 64 | 179 | 67 | 50 | 65 | 66 |
| `toy-labeled` | 17 | 146 | 67 | 10 | 18 | 26 |
| `toy-multi-labeled` | 5 | 73 | 39 | 4 | 6 | 17 |
| `large` | 127 | 126 | 126 | 127 | 157 | 132 |
| `large-labeled` | 29 | 30 | 29 | 29 | 73 | 29 |
| `large-multi-labeled` | 50 | 61 | 51 | 47 | 136 | 50 |
| `general` | 7 | 202 | 132 | 7 | 8 | 21 |

The whole search, in seconds. These vary much more from run to run, often by 20% to 40%,
so smaller differences say nothing:

| Graph | `auto` | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- | --- |
| `karate` | 7.1 | 8.7 | 9.0 | 8.7 | 10.1 | 9.3 |
| `small-labeled` | 4.7 | 7.8 | 8.2 | 5.2 | 4.4 | 5.3 |
| `toy-labeled` | 3.7 | 9.0 | 6.6 | 4.2 | 4.0 | 4.5 |
| `toy-multi-labeled` | 2.0 | 3.6 | 2.8 | 1.6 | 1.8 | 2.6 |
| `large` | 5.0 | 4.6 | 4.9 | 5.7 | 6.0 | 4.8 |
| `large-labeled` | 5.8 | 6.7 | 6.7 | 5.8 | 6.4 | 6.4 |
| `large-multi-labeled` | 8.4 | 10.0 | 8.8 | 10.6 | 10.0 | 9.4 |
| `general` | 1.1 | 3.2 | 2.9 | 1.0 | 1.5 | 2.0 |

With a results folder:

| Graph | `auto` | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- | --- |
| `karate` | 7.6 | 8.6 | 8.2 | 7.2 | 9.5 | 7.7 |
| `small-labeled` | 4.8 | 7.5 | 7.6 | 6.0 | 5.5 | 5.7 |
| `toy-labeled` | 3.7 | 8.2 | 7.5 | 3.6 | 4.1 | 4.9 |
| `toy-multi-labeled` | 2.4 | 3.9 | 3.2 | 2.1 | 2.0 | 2.7 |
| `large` | 5.0 | 5.3 | 4.7 | 5.2 | 4.7 | 4.3 |
| `large-labeled` | 6.8 | 5.8 | 7.2 | 7.4 | 7.3 | 6.1 |
| `large-multi-labeled` | 8.4 | 8.7 | 8.0 | 9.8 | 10.3 | 9.5 |
| `general` | 1.2 | 2.9 | 2.7 | 1.3 | 1.1 | 1.5 |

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

| Graph | `auto` | `canonical` | `isomorphism` | `smallest` | `lookup` | `backward` |
| --- | --- | --- | --- | --- | --- | --- |
| `toy-labeled` | 1.09 | 7.15 | 6.40 | 0.71 | 0.83 | 1.42 |
| `toy-multi-labeled` | 0.46 | 3.48 | 1.58 | 0.32 | 0.68 | 1.12 |
| `general` | 0.14 | 2.92 | 0.93 | 0.12 | 0.32 | 0.66 |

`--backends` compares the whole search on the two backends, in memory and with the default
settings of `mine`, and checks that both give the same result:

```bash
python benchmarks/bench_mining.py --backends --repeat 1
```

| Graph | Largest size | C++ (s) | Python (s) | C++ is faster by |
| --- | --- | --- | --- | --- |
| `karate` | 5 | 13.3 | 155.5 | 12 times |
| `small-labeled` | 5 | 2.2 | 29.0 | 13 times |
| `toy-labeled` | 13 | 0.6 | 5.8 | 10 times |
| `toy-multi-labeled` | 9 | 0.3 | 2.9 | 11 times |
| `large` | 4 | 4.9 | 87.6 | 18 times |
| `general` | 2 | 0.1 | 1.2 | 10 times |

These are single runs in December 2026, on the same kind of machine with 4 cores. In C++,
almost all of the time goes to choosing instances: `karate` takes 5 to 6 seconds with
`greedy` selection, and the rest is the second stage of `two-stage`.

## Beam Widths

`--beams` compares [beam searches](../docs/theory/mining.md#beam-search) with the full
one, with the default settings. *Of the best 10* counts how many of the full search's
best patterns a beam search found:

```bash
python benchmarks/bench_mining.py --beams --repeat 1 --graphs small-labeled toy-labeled \
	toy-multi-labeled large-labeled large-multi-labeled
```

| Graph | Largest size | Beam width | Time (s) | Patterns scored | Most bits saved | Of the best 10 |
| --- | --- | --- | --- | --- | --- | --- |
| `small-labeled` | 5 | all | 1.60 | 7,514 | 318 | 10 of 10 |
| `small-labeled` | 5 | 1 | 0.07 | 71 | 228 | 0 of 10 |
| `small-labeled` | 5 | 4 | 0.20 | 223 | 297 | 6 of 10 |
| `small-labeled` | 5 | 10 | 0.26 | 487 | 318 | 9 of 10 |
| `small-labeled` | 5 | 50 | 0.55 | 1,659 | 318 | 10 of 10 |
| `small-labeled` | 5 | 200 | 0.97 | 4,075 | 318 | 10 of 10 |
| `toy-labeled` | 13 | all | 0.54 | 1,993 | 183 | 10 of 10 |
| `toy-labeled` | 13 | 1 | 0.01 | 54 | 150 | 0 of 10 |
| `toy-labeled` | 13 | 4 | 0.02 | 126 | 150 | 0 of 10 |
| `toy-labeled` | 13 | 10 | 0.05 | 261 | 150 | 0 of 10 |
| `toy-labeled` | 13 | 50 | 0.16 | 842 | 183 | 10 of 10 |
| `toy-labeled` | 13 | 200 | 0.33 | 1,551 | 183 | 10 of 10 |
| `toy-multi-labeled` | 9 | all | 0.18 | 643 | 7 | 9 of 9 |
| `toy-multi-labeled` | 9 | 1 | 0.00 | 28 | 0 | 0 of 9 |
| `toy-multi-labeled` | 9 | 4 | 0.00 | 31 | 0 | 0 of 9 |
| `toy-multi-labeled` | 9 | 10 | 0.02 | 158 | 7 | 9 of 9 |
| `toy-multi-labeled` | 9 | 50 | 0.10 | 473 | 7 | 9 of 9 |
| `toy-multi-labeled` | 9 | 200 | 0.21 | 643 | 7 | 9 of 9 |
| `large-labeled` | 3 | all | 10.40 | 272 | 19,602 | 10 of 10 |
| `large-labeled` | 3 | 1 | 2.53 | 34 | 19,602 | 3 of 10 |
| `large-labeled` | 3 | 4 | 10.83 | 87 | 19,602 | 8 of 10 |
| `large-labeled` | 3 | 10 | 10.36 | 152 | 19,602 | 10 of 10 |
| `large-labeled` | 3 | 50 | 13.38 | 272 | 19,602 | 10 of 10 |
| `large-labeled` | 3 | 200 | 13.76 | 272 | 19,602 | 10 of 10 |
| `large-multi-labeled` | 3 | all | 17.12 | 2,375 | 3,596 | 10 of 10 |
| `large-multi-labeled` | 3 | 1 | 11.88 | 87 | 3,537 | 3 of 10 |
| `large-multi-labeled` | 3 | 4 | 13.10 | 246 | 3,596 | 7 of 10 |
| `large-multi-labeled` | 3 | 10 | 13.54 | 492 | 3,596 | 8 of 10 |
| `large-multi-labeled` | 3 | 50 | 16.66 | 1,452 | 3,596 | 10 of 10 |
| `large-multi-labeled` | 3 | 200 | 18.72 | 2,371 | 3,596 | 10 of 10 |

These are the C++ backend's times in December 2026, on a machine with 4 cores. They are
single runs, and those of the last two graphs vary by several seconds.

## Ways to Search

`--searches` gives every [way to search](../docs/theory/mining.md#the-search) the same
time, without a largest size. The first columns are the bits that the best pattern found
within 1, 3 and 10 seconds saves, by its first score:

```bash
python benchmarks/bench_mining.py --searches --graphs karate small-labeled toy-labeled \
	toy-multi-labeled large-labeled large-multi-labeled
```

| Graph | Search | 1 s | 3 s | 10 s | Patterns | Largest size | Ended after (s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `karate` | breadth-first | 208 | 208 | 208 | 23 | 5 |  |
| `karate` | beam | 208 | 208 | 208 | 23 | 5 |  |
| `karate` | depth-first | 208 | 208 | 208 | 19 | 6 |  |
| `karate` | best-first | 208 | 208 | 208 | 19 | 6 |  |
| `karate` | random | 208 | 208 | 208 | 30 | 8 |  |
| `small-labeled` | breadth-first | 267 | 297 | 297 | 7,514 | 5 | 3.2 |
| `small-labeled` | beam | 297 | 350 | 350 | 9,166 | 11 |  |
| `small-labeled` | depth-first | 350 | 352 | 352 | 789 | 39 |  |
| `small-labeled` | best-first | 350 | 352 | 352 | 3,813 | 21 |  |
| `small-labeled` | random | 325 | 366 | 366 | 2,242 | 39 |  |
| `toy-labeled` | breadth-first | 141 | 183 | 183 | 1,993 | 12 | 1.1 |
| `toy-labeled` | beam | 183 | 183 | 183 | 842 | 12 | 0.3 |
| `toy-labeled` | depth-first | 183 | 183 | 183 | 1,993 | 12 | 1.2 |
| `toy-labeled` | best-first | 183 | 183 | 183 | 1,993 | 12 | 1.2 |
| `toy-labeled` | random | 183 | 183 | 183 | 1,993 | 12 | 0.9 |
| `toy-multi-labeled` | breadth-first | 7 | 7 | 7 | 643 | 8 | 0.4 |
| `toy-multi-labeled` | beam | 7 | 7 | 7 | 473 | 8 | 0.2 |
| `toy-multi-labeled` | depth-first | 7 | 7 | 7 | 643 | 8 | 0.4 |
| `toy-multi-labeled` | best-first | 7 | 7 | 7 | 643 | 8 | 0.4 |
| `toy-multi-labeled` | random | 7 | 7 | 7 | 643 | 8 | 0.3 |
| `large-labeled` | breadth-first | 13,480 | 16,099 | 18,874 | 272 | 3 |  |
| `large-labeled` | beam | 13,480 | 16,099 | 18,874 | 272 | 3 |  |
| `large-labeled` | depth-first | 13,480 | 15,912 | 18,874 | 57 | 5 |  |
| `large-labeled` | best-first | 0 | 13,480 | 18,874 | 34 | 3 |  |
| `large-labeled` | random | 13,480 | 16,962 | 16,962 | 127 | 7 |  |
| `large-multi-labeled` | breadth-first | 0 | 2,675 | 3,334 | 2,101 | 3 |  |
| `large-multi-labeled` | beam | 0 | 2,230 | 3,334 | 1,452 | 3 |  |
| `large-multi-labeled` | depth-first | 0 | 2,230 | 3,334 | 82 | 3 |  |
| `large-multi-labeled` | best-first | 0 | 2,230 | 3,334 | 82 | 3 |  |
| `large-multi-labeled` | random | 2,230 | 2,821 | 3,296 | 183 | 5 |  |

A longer search of `small-labeled` found these:

| Search | 10 s | 30 s | 60 s | Patterns | Largest size |
| --- | --- | --- | --- | --- | --- |
| beam | 350 | 445 | 491 | 24,652 | 20 |
| depth-first | 352 | 352 | 364 | 1,429 | 42 |
| best-first | 352 | 352 | 352 | 21,977 | 37 |
| random | 366 | 366 | 398 | 15,744 | 41 |

These are single runs of the C++ backend in December 2026, on a machine with 4 cores,
with three searches at a time for `karate`, the `large` graphs and the second table. What
was found by a given second varies between runs. At the time, the second stage of the
scoring was for the best 10 patterns of each size, not 50.

## Collections

`--collections` mines [collections of graphs](../docs/theory/mining.md#collections-of-graphs)
of different sizes, up to pattern size 3 and with the default settings. The graphs are
random but look like molecules: 10 to 30 vertices of degree at most 4, few cycles, and 4
labels of which some are far more common than others:

```bash
python benchmarks/bench_mining.py --collections
```

| Graphs | Vertices | Edges | Patterns | Instances | Bits saved | Graphs with the best | C++ (s) | Python (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | 231 | 247 | 103 | 1,519 | 407 | 10 | 0.02 | 0.31 |
| 100 | 2,098 | 2,229 | 207 | 14,077 | 3,618 | 85 | 0.14 | 2.5 |
| 1,000 | 20,320 | 21,638 | 277 | 137,272 | 36,240 | 837 | 1.6 | 27 |
| 10,000 | 199,306 | 212,397 | 285 | 1,350,248 | 364,163 | 9,324 | 21 |  |

These are medians of 3 runs in December 2026, on a machine with 4 cores. The time grows
about as fast as the number of instances. Most of it goes to choosing instances, which is
quick because each graph is small. The same 1,000 graphs put side by side in one graph have
the same patterns and instances, but took 97 seconds in C++ instead of 1.6, because the
instances are then chosen in one graph with 20,320 vertices.

## Anomalies

`bench_anomalies.py` times `itgad`, next to the mining that comes before it. The graph
`orders` consists of small separate parts that are mostly alike, and `network` is a random
graph with 4 vertex labels:

```bash
ITGM_FORCE_PURE=1 python benchmarks/bench_anomalies.py --sizes 100 1000
python benchmarks/bench_anomalies.py  # the C++ backend
```

From a run in December 2026 on one Linux machine with the C++ backend, in seconds:

| Graph | Vertices | Places with the Norm | Mining | Finding the Instances Again | 1 Change | 2 Changes | Extra Parts |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `orders` | 409 | 99 | 0.058 | 0.00034 | 0.00099 | 0.00083 | 0.00062 |
| `orders` | 4,124 | 954 | 1.4 | 0.0031 | 0.0052 | 0.0055 | 0.0064 |
| `orders` | 20,748 | 4,789 | 10 | 0.019 | 0.031 | 0.034 | 0.037 |
| `network` | 100 | 79 | 0.11 | 0.00018 | 0.00062 | 0.0011 | 0.0023 |
| `network` | 1,000 | 289 | 1.9 | 0.0011 | 0.0067 | 0.038 | 0.016 |
| `network` | 5,000 | 1,354 | 6.6 | 0.0068 | 0.037 | 0.22 | 0.14 |

The times for changes and extra parts include finding the instances of the norm, which mining
has done before. That is the only work that is repeated, and here it takes less than 1% of the
mining time.

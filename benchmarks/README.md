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
python benchmarks/bench_compression.py --out compression.csv
python benchmarks/bench_compression.py --write benchmarks/graphs/planted
build/benchmarks/itgm-bench-compression > compression-cpp.csv
python benchmarks/bench_compression.py --summary compression.csv compression-cpp.csv
```

From a run in December 2026 on one Linux machine, in Python (with the C++ backend,
which does not do compression yet), on the graph with 10,000 vertices and 20,000
edges:

| Mode | compress | length | checked length | decompress |
| --- | --- | --- | --- | --- |
| collapsing | 0.085 s | 0.028 s | 0.032 s |  |
| non-collapsing | 0.071 s | 0.018 s | 0.022 s |  |
| lossless | 0.107 s | 0.045 s | 0.047 s | 0.071 s |

and in the C++ library:

| Mode | compress | length | checked length | decompress |
| --- | --- | --- | --- | --- |
| collapsing | 0.013 s | 0.004 s | 0.005 s |  |
| non-collapsing | 0.011 s | 0.002 s | 0.002 s |  |
| lossless | 0.013 s | 0.003 s | 0.003 s | 0.010 s |

A length only counts what the compression changes: the data graph's counts are
found once and kept with the graph, and each length adjusts them for the edges
the instances touch, so scoring many patterns on one data graph costs little
more than the instances themselves.

## Instance Selection

`bench_selection.py` times `select_instances` where it is hard: on the same data
graphs, with all their paths of 3 vertices as candidates, about $8n$ of them, each
overlapping dozens of others. It also prints how many instances each method
chooses and the lossless $L(D \mid H)$ they give.

```bash
python benchmarks/bench_selection.py
```

From a run in December 2026 on one Linux machine (C++ backend):

| Vertices | Candidates | Method | Time | Chosen | $L(D \mid H)$ |
| --- | --- | --- | --- | --- | --- |
| 300 | 2,395 | no instances |  | 0 | 10,741 |
| 300 | 2,395 | greedy | 0.21 s | 93 | 7,590 |
| 300 | 2,395 | swaps | 0.32 s | 98 | 7,485 |
| 300 | 2,395 | auto | 0.57 s | 98 | 7,485 |
| 1,000 | 8,087 | no instances |  | 0 | 42,671 |
| 1,000 | 8,087 | greedy | 0.75 s | 306 | 30,288 |
| 1,000 | 8,087 | swaps | 1.6 s | 324 | 29,760 |
| 1,000 | 8,087 | auto | 1.9 s | 324 | 29,760 |

Here `auto` gives up on the exact search and returns the `swaps` set. Computing
the parts of the length that belong to each candidate takes most of the time of
`greedy`.

`itgm-bench-compression` also times finding these paths with `find_instances` and
choosing among them. The instances and lengths are the same as in Python. These
times were all measured on one machine, a slower one than for the table above:

| Vertices | Candidates | Operation | Python | C++ |
| --- | --- | --- | --- | --- |
| 1,000 | 8,087 | find | 0.18 s | 0.013 s |
| 1,000 | 8,087 | greedy | 0.95 s | 0.050 s |
| 1,000 | 8,087 | auto | 2.5 s | 0.27 s |
| 10,000 | 81,849 | find | 2.6 s | 0.21 s |
| 10,000 | 81,849 | greedy | 8.9 s | 1.7 s |
| 10,000 | 81,849 | auto | 25 s | 4.1 s |

On the larger graph, C++ spends much of its time on exact lengths of subset codes,
which need big integers.

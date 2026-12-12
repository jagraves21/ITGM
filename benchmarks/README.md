# Benchmarks

Timing scripts for the graph codes, in Python and in C++, on the same seeded
graphs. They are **not** run by pytest; CI only checks that they run on the
smallest graphs.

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
python benchmarks/bench_codes.py --out python.csv
build/benchmarks/itgm-bench-codes benchmarks/graphs > cpp.csv   # after building cpp/
python benchmarks/bench_codes.py --summary python.csv cpp.csv
```

Both runners time five operations on each graph, under its minimal type and the
default code settings: `length` (the exact codeword length), `theoretical` (the
theoretical length), `canonical` (the refined canonical form), `encode` and
`decode`. Each time is the median of `--repeat` runs (default 5); an operation
whose first run takes longer than `--max-seconds` (default 10) is timed once.
`--max-vertices N` skips the larger graphs. Run the Python script with
`ITGM_FORCE_PURE=1` to be sure it times the pure-Python code.

The CSV columns are `backend, operation, family, vertices, edges, seconds`.
`--summary` prints one Markdown table per operation with the time of each
backend and the C++ speed-up.

## What to Expect

From the first run (December 2026, one Linux machine): the C++ library is about
5 to 30 times faster than Python on lengths, 5 to 18 times faster on the canonical
form, and 3 to 14 times faster on encoding and decoding graphs with up to a few
hundred edges. On graphs with thousands of edges, encoding and decoding spend
nearly all their time ranking and unranking one large subset (the 1s of the
incidence matrix) with big integers, and the C++ code is only 1 to 5 times faster
there: Python's integers have fast multiplication, and ours multiplies only by
machine words.

The refined canonical form is slow on sparse graphs with many small, alike
components (average degree 2 with 1,000 vertices: up to 16 seconds in C++ and
many minutes in Python), since its search explores each of them. Encoding, which
needs the canonical form, is slow there too; lengths and decoding are not.

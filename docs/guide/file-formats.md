# File Formats

ITGM's own files are plain text: a graph file (`.itgm`) holds graphs with
integer labels, and a separate label file (`.labels`) holds the names behind
them. An instance file (`.instances`) lists where a pattern occurs in a graph. The
miner saves a folder of text and binary files. Other formats are read and written by
converters. This page describes the files, lists the example graphs in `docs/examples/`,
and shows the converters in Python; [Command-Line Tools](command-line.md#converting-files) shows them with
`itgm convert`.

## Graph Files

A graph file starts with `itgm graph 1` for one graph, or `itgm dataset 1` for
several. The optional `alphabets V U D` line gives the vertex, undirected edge
and directed edge alphabet sizes; without it they are the largest labels used,
plus one. Then each graph is a block:

| Line | Meaning |
| --- | --- |
| `graph <n>` | starts a graph with vertices $0, 1, \ldots, n - 1$ |
| `v <i> <labels...>` | the labels of vertex $i$ (omitted for an unlabeled graph) |
| `u <vertices...> [: <labels...>]` | an undirected edge or hyperedge, with its labels |
| `d <tail...> -> <head...> [: <labels...>]` | a directed edge or hyperedge, with its labels |

`#` starts a comment, and blank lines are ignored. A molecule fragment, a
carbon bonded to two hydrogens:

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

## Label Files

A label file starts with `itgm labels 1`, then has up to three sections,
`[vertex]`, `[undirected]` and `[directed]`, each with one `<label> <name>` line
per label. The molecule's names:

```text
itgm labels 1
[vertex]
0 C
1 H
```

In Python, `read_dataset` and `write_dataset` take the label file as `labels`:

```pycon
>>> from itgm import Dataset, GraphBuilder, LabelMap, LabelMaps
>>> from itgm.io import read_dataset, write_dataset
>>> b = GraphBuilder()
>>> c, h1, h2 = b.add_vertex(0), b.add_vertex(1), b.add_vertex(1)
>>> b.add_edge([c, h1]), b.add_edge([c, h2])  # edge numbers
(0, 1)
>>> data = Dataset(b.build(), LabelMaps(vertex=LabelMap(["C", "H"])))
>>> write_dataset(data, "mol.itgm", labels="mol.labels")
>>> read_dataset("mol.itgm", labels="mol.labels") == data
True
```

Malformed files raise `itgm.FormatError`, naming the file and line.

## Instance Files

An instance file lists [instances](../theory/compression.md#instances) of a
pattern in a data graph. It starts with `itgm instances 1`, then has one line per
instance: `i`, the data vertices that play pattern vertices $0, 1, 2, \ldots$, a
colon, and the data edges that play pattern edges $0, 1, 2, \ldots$. Vertices and
edges are numbered from 0, edges in the order of the graph file. The instances of
[`compression-pattern`](../examples/compression-pattern/) in
[`compression-data`](../examples/compression-data/):

```text
itgm instances 1
i 0 1 2 3 : 1 2 3 4
i 4 5 2 3 : 6 5 7 4
i 7 8 9 10 : 10 11 12 13
```

The colon and the edges can be left out when only one choice of edges fits, which
is always so without parallel edges. `#` starts a comment, and blank lines are
ignored. Instances may overlap.

In a [collection of graphs](command-line.md#collections-of-graphs), a line `graph I`
says that the instances after it are in graph $I$, counting from 0. Their vertices and
edges are numbered within that graph:

```text
itgm instances 1
graph 0
i 0 1 2 : 0 1 2
graph 3
i 4 2 3 : 5 1 2
```

`itgm instances` prints such a file, and `itgm score` and `itgm compress` read one
with `--instances`. In Python, `read_instances` also takes the data and the
pattern, to check the instances and fill in their edges
(`read_collection_instances` and `write_collection_instances` do the same for a
collection):

```pycon
>>> from itgm.compression import find_instances
>>> from itgm.io import read_graph, read_instances, write_instances
>>> d = read_graph("docs/examples/compression-data/compression-data.itgm")
>>> h = read_graph("docs/examples/compression-pattern/compression-pattern.itgm")
>>> write_instances(find_instances(d, h), "found.instances")
>>> read_instances("found.instances", d, h) == find_instances(d, h)
True
```

## Results Folders

`itgm mine --output FOLDER` saves these files (see
[Finding Patterns](mining.md#saved-results)). `itgm results` and
`itgm.mining.open_run` read them, so most programs need nothing below.

| File | Holds |
| --- | --- |
| `data.itgm`, `data.labels` | the data graph, or all graphs of a [collection](mining.md#collections-of-graphs), and the label names if there are any |
| `initial.itgm` | if the search had [initial patterns](mining.md#starting-from-your-own-patterns), these as one dataset, with the label numbers of the data |
| `patterns.itgm` | the graph of every saved pattern, as one dataset |
| `patterns.bin` | a record for each pattern, with its scores |
| `chosen.instances.bin` | the disjoint instances behind each score |
| `size-0001.instances.bin`, ... or `all.instances.bin` | with `--save-instances all`, every instance of each pattern: one file for each size, or a single one with `--combine` |
| `children.bin`, `parents.bin` | with `--extension-graph`, which patterns grow into which |
| `importance.bin` | if the search had an [`importance` function](mining.md#your-own-functions), what it returned for each pattern |
| `graphs.bin` | for a collection, how many of its graphs have each pattern |
| `run.txt` | the settings, how far the search got and why it ended |

A pattern keeps its ID, `0, 1, 2, ...` in the order the patterns were found, in every
file. While a search runs, or after it stopped early, the folder also has a
`checkpoint.txt` that says what is finished, and one file of chosen instances for each
size.

A search that extends [one pattern at a time](mining.md#one-pattern-at-a-time) has these
files instead until it is finished, and all others as in the table:

| File | Holds |
| --- | --- |
| `search.txt` | where the search is: a line for each pattern found, which ones wait to be extended, and the scores of those that can be among the best |
| `search.itgm` | the graphs of these patterns, as one dataset |
| `lists-0001.instances.bin`, ... | every instance of the patterns that are still needed |

The comments at the top of `src/itgm/mining/state.py` describe the lines of `search.txt`.
Its last line is a checksum of both files.

### Binary Files

The `.bin` files hold fixed-width numbers. Each starts with the same 40-byte header:

| Field | Bytes |
| --- | --- |
| name of the format: `ITGMINST`, `ITGMPATT`, `ITGMCHLD`, `ITGMPRNT`, `ITGMIMPT` or `ITGMGRPH` | 8 |
| byte-order mark, the number `0x01020304` | 4 |
| format version, 1 | 2 |
| bytes per instance number: 2 or 4, or 0 in a file without instances | 2 |
| number of records | 8 |
| position of the first record | 8 |
| run number, a checksum of the data graph, the initial patterns and the settings, also in `run.txt` | 8 |

Numbers are written in the byte order of the machine that writes the file. A machine with
the other order sees the mark's bytes reversed, and swaps the bytes of each number as it
reads. Files with different run numbers do not belong together.

All records in a file have the same length and are sorted by their first number, so a
program can find one by binary search without reading the rest.

| File | Fields of a record (bytes) |
| --- | --- |
| `patterns.bin` | pattern ID (8), position (8) and length (8) of its text in `patterns.itgm`, number of instances (8), $L(H)$ (8) and $L(D \mid H)$ (8) as floating-point numbers, size (4), and flags (4): 1 if its chosen instances are proven to be the best, plus 2 if a `filter` function hid it |
| `children.bin` | ID of a parent (8), ID of a child (8) |
| `parents.bin` | ID of a child (8), ID of a parent (8) |
| `importance.bin` | pattern ID (8), importance (8) as a floating-point number |
| `graphs.bin` | pattern ID (8), number of graphs (8) |
| `.instances.bin` files | pattern ID (8), number of instances (8), position of the first one (8), numbers per instance (4), CRC-32 checksum of the instances (4) |

In an instance file, the instances come between the header and the records, one pattern
after another, each starting at a multiple of 8 bytes. An instance is the data vertices
that play pattern vertices $0, 1, 2, \ldots$. The data edges that play pattern edges
$0, 1, 2, \ldots$ follow only if some instance of the pattern has parallel edges to choose
from; the numbers per instance tell. The pattern's labels are not repeated. In
multi-labeled data they say which labels an instance uses. In a collection, the vertices
of all graphs are numbered in one sequence, those of graph 0 first, and the edges
likewise.

For example, this reads the first pattern's instances without ITGM's reader:

```pycon
>>> from itgm.mining import mine
>>> data = read_graph("docs/examples/toy-labeled-graph/toy-labeled-graph.itgm")
>>> result = mine(data, top_k=1, max_size=3, output="people")
>>> from pathlib import Path
>>> from struct import unpack_from
>>> file = Path("people/chosen.instances.bin").read_bytes()
>>> name, mark, version, width, count, first, run = unpack_from("=8sIHHQQQ", file)
>>> name, mark == 0x01020304, version, width, count
(b'ITGMINST', True, 1, 2, 1)
>>> number, instances, position, per_instance, checksum = unpack_from("=QQQII", file, first)
>>> number, instances, per_instance
(48, 4, 4)
>>> numbers = unpack_from(f"={instances * per_instance}H", file, position)
>>> [numbers[i : i + per_instance] for i in range(0, len(numbers), per_instance)]
[(0, 1, 8, 9), (3, 2, 17, 18), (6, 4, 26, 27), (7, 5, 29, 30)]
```

## Example Graphs

The [example graphs](../theory/graph-types.md#example-graphs) are in
`docs/examples/`, one folder each. The folder `docs/examples/<name>/` holds the
graph file `<name>.itgm`, the label file `<name>.labels` if the graph has label
names, and the graph's picture, `<name>.svg`, drawn from `<name>.tex`. The
vertices are numbered $0, 1, 2, \ldots$ in the order the theory lists them.

| Example | Graph | Label Names |
| --- | --- | --- |
| [`graph`](../examples/graph/) | [A simple graph](../theory/graph-types.md#graph-a-simple-graph) |  |
| [`directed-graph`](../examples/directed-graph/) | [A directed graph](../theory/graph-types.md#directed-graph-a-directed-graph) |  |
| [`mixed-graph`](../examples/mixed-graph/) | [A mixed graph](../theory/graph-types.md#mixed-graph-a-mixed-graph) |  |
| [`hypergraph-encoding`](../examples/hypergraph-encoding/) | [A hypergraph with a loop](../theory/graph-types.md#hypergraph-encoding-a-hypergraph-with-a-loop) |  |
| [`multigraph`](../examples/multigraph/) | [A directed multigraph](../theory/graph-types.md#multigraph-a-directed-multigraph) |  |
| [`graph-labeling`](../examples/graph-labeling/) | [A labeled graph](../theory/graph-types.md#graph-labeling-a-labeled-graph) | yes |
| [`multigraph-labeling`](../examples/multigraph-labeling/) | [A labeled multigraph](../theory/graph-types.md#multigraph-labeling-a-labeled-multigraph) | yes |
| [`toy-labeled-graph`](../examples/toy-labeled-graph/) | [A labeled graph of people](../theory/graph-types.md#toy-labeled-graph-a-labeled-graph-of-people) | yes |
| [`toy-multi-labeled-graph-pattern`](../examples/toy-multi-labeled-graph-pattern/) | [A multi-labeled graph](../theory/graph-types.md#toy-multi-labeled-graph-pattern-a-multi-labeled-graph) | yes |
| [`molecules`](../examples/molecules/) | [A collection of six molecules](../theory/graph-types.md#molecules-a-collection-of-graphs) | yes |
| [`compression-data`](../examples/compression-data/) | [A graph to compress](../theory/compression.md#the-example) | yes |
| [`compression-pattern`](../examples/compression-pattern/) | [A pattern with two instances in it](../theory/compression.md#the-example) | yes |
| [`compression-collapsing`](../examples/compression-collapsing/) | [Its collapsing compression](../theory/compression.md#collapsing-compression) | yes |
| [`compression-non-collapsing`](../examples/compression-non-collapsing/) | [Its non-collapsing compression](../theory/compression.md#non-collapsing-compression) | yes |
| [`orders`](../examples/orders/) | [Seven orders, some with anomalies](../theory/anomalies.md#example) | yes |

`graph/graph.itgm`, the simple graph:

<!-- example: graph -->
```text
itgm graph 1
alphabets 0 0 0
graph 6
u 0 1
u 1 2
u 1 3
u 2 3
u 4 5
```

`multigraph-labeling/multigraph-labeling.itgm`, a labeled multigraph, with its
vertices $w, x, y, z$ numbered $0, 1, 2, 3$:

<!-- example: multigraph-labeling -->
```text
itgm graph 1
alphabets 3 5 0
graph 4
v 0 0
v 1 1
v 2 2
v 3 0
u 0 1 : 0
u 0 1 : 2
u 0 2 : 1
u 1 2 : 4
u 1 3 : 3
u 1 3 : 1
u 2 3 : 0
```

and `multigraph-labeling/multigraph-labeling.labels`:

```text
itgm labels 1
[vertex]
0 α
1 β
2 γ
[undirected]
0 ζ
1 ξ
2 ρ
3 τ
4 ω
```

## Other Formats

| Format | Python Read | Python Write | C++ (`itgm::io`) | `itgm convert` Name |
| --- | --- | --- | --- | --- |
| [SUBDUE](https://github.com/gromgull/subdue) `.g` | `read_subdue` | `write_subdue` | the same names | `subdue` |
| gSpan / FSG transactions | `read_gspan` | `write_gspan` | the same names | `gspan` |
| Edge lists ([SNAP](https://snap.stanford.edu/data/), [KONECT](http://konect.cc/)) | `read_edgelist` | `write_edgelist` | the same names | `edgelist` |
| [TU Dortmund datasets](https://chrsmrrs.github.io/datasets/) (MUTAG, PROTEINS, ...) | `read_tudataset` | | `read_tudataset` | `tu` |
| [networkx](https://networkx.org/) `Graph`, `DiGraph`, `MultiGraph`, `MultiDiGraph` | `from_networkx` | `to_networkx` | | |
| GraphML, GML (through networkx) | | | | `graphml`, `gml` (Python tools only) |

The `.itgm`, `.labels` and `.instances` files are read and written in both languages
(`read_dataset`, `write_dataset`, `read_label_maps`, `read_instances` and so on; see
[Using ITGM in C++](cpp.md#headers-and-names)), and the C++ functions write the
same text as the Python ones.

Readers number label names in order of first appearance and return them in the
dataset's label maps; writers use the dataset's label maps for names. So a
graph read back may number its labels differently:

```pycon
>>> from itgm.io import read_subdue, write_subdue
>>> data = read_dataset(
... 	"docs/examples/multigraph-labeling/multigraph-labeling.itgm",
... 	labels="docs/examples/multigraph-labeling/multigraph-labeling.labels",
... )
>>> write_subdue(data, "labeled.g")
>>> back = read_subdue("labeled.g")
>>> data.label_maps.undirected
LabelMap(['ζ', 'ξ', 'ρ', 'τ', 'ω'])
>>> back.label_maps.undirected
LabelMap(['ζ', 'ρ', 'ξ', 'ω', 'τ'])
```

The networkx converters need
`pip install "itgm[networkx] @ git+https://github.com/jagraves21/ITGM.git"`.
Formats that networkx reads, such as GraphML, GML and Pajek, go through it:

```python
import networkx as nx
from itgm.io import from_networkx

data = from_networkx(nx.read_graphml("graph.graphml"), vertex_label="type")
```

# File Formats

ITGM's own files are plain text: a graph file (`.itgm`) holds graphs with
integer labels, and a separate label file (`.labels`) holds the names behind
them. An instance file (`.instances`) lists where a pattern occurs in a graph. Other formats are read and written by converters. This page describes the
files, lists the example graphs in `docs/examples/`, and shows the converters in
Python; [Command-Line Tools](command-line.md#converting-files) shows them with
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

`itgm instances` prints such a file, and `itgm score` and `itgm compress` read one
with `--instances`. In Python, `read_instances` also takes the data and the
pattern, to check the instances and fill in their edges:

```pycon
>>> from itgm.compression import find_instances
>>> from itgm.io import read_graph, read_instances, write_instances
>>> d = read_graph("docs/examples/compression-data/compression-data.itgm")
>>> h = read_graph("docs/examples/compression-pattern/compression-pattern.itgm")
>>> write_instances(find_instances(d, h), "found.instances")
>>> read_instances("found.instances", d, h) == find_instances(d, h)
True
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
| [`toy-multi-labeled-graph-pattern`](../examples/toy-multi-labeled-graph-pattern/) | [A multi-labeled graph](../theory/graph-types.md#toy-multi-labeled-graph-pattern-a-multi-labeled-graph) | yes |
| [`compression-data`](../examples/compression-data/) | [A graph to compress](../theory/compression.md#the-example) | yes |
| [`compression-pattern`](../examples/compression-pattern/) | [A pattern with two instances in it](../theory/compression.md#the-example) | yes |
| [`compression-collapsing`](../examples/compression-collapsing/) | [Its collapsing compression](../theory/compression.md#collapsing-compression) | yes |
| [`compression-non-collapsing`](../examples/compression-non-collapsing/) | [Its non-collapsing compression](../theory/compression.md#non-collapsing-compression) | yes |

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

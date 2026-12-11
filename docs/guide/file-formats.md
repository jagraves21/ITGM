# File Formats

ITGM's own files are plain text: a graph file (`.itgm`) holds graphs with
integer labels, and a separate label file (`.labels`) holds the names behind
them. Other formats are read and written by converters. This page describes the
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

## Example Graphs

The [example graphs](../theory/graph-types.md#example-graphs) are in
`docs/examples/`, with their vertices $a, b, c, \ldots$ numbered
$0, 1, 2, \ldots$. Labeled examples also have a `.labels` file.

### `path`

[A simple graph](../theory/graph-types.md#path-a-simple-graph).

<!-- example: path -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
u 0 1
u 1 2
u 2 3
```

### `directed`

[A directed graph](../theory/graph-types.md#directed-a-directed-graph).

<!-- example: directed -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
d 0 -> 3
d 2 -> 0
d 3 -> 1
```

### `mixed`

[A mixed graph](../theory/graph-types.md#mixed-a-mixed-graph).

<!-- example: mixed -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
u 0 1
u 1 2
u 2 3
d 0 -> 3
d 2 -> 0
d 3 -> 1
```

### `hypergraph`

[A hypergraph with a loop](../theory/graph-types.md#hypergraph-a-hypergraph-with-a-loop).

<!-- example: hypergraph -->
```text
itgm graph 1
alphabets 0 0 0
graph 6
u 0 2
u 0 2 4
u 1
u 2 3 5
```

### `multigraph`

[A multigraph](../theory/graph-types.md#multigraph-a-multigraph).

<!-- example: multigraph -->
```text
itgm graph 1
alphabets 0 0 0
graph 4
u 0 1
u 0 1
u 1 2
u 2 3
```

### `labeled-path`

[A labeled graph](../theory/graph-types.md#labeled-path-a-labeled-graph).

<!-- example: labeled-path -->
```text
itgm graph 1
alphabets 2 2 0
graph 4
v 0 0
v 1 1
v 2 0
v 3 1
u 0 1 : 0
u 1 2 : 1
u 2 3 : 0
```

`labeled-path.labels`:

```text
itgm labels 1
[vertex]
0 A
1 B
[undirected]
0 x
1 y
```

### `labeled-mixed`

[A labeled mixed graph](../theory/graph-types.md#labeled-mixed-a-labeled-mixed-graph).

<!-- example: labeled-mixed -->
```text
itgm graph 1
alphabets 2 2 1
graph 4
v 0 0
v 1 1
v 2 0
v 3 1
u 0 1 : 0
u 1 2 : 1
u 2 3 : 0
d 0 -> 3 : 0
d 2 -> 0 : 0
d 3 -> 1 : 0
```

`labeled-mixed.labels`:

```text
itgm labels 1
[vertex]
0 A
1 B
[undirected]
0 x
1 y
[directed]
0 z
```

### `multi-labeled-path`

[A multi-labeled graph](../theory/graph-types.md#multi-labeled-path-a-multi-labeled-graph).

<!-- example: multi-labeled-path -->
```text
itgm graph 1
alphabets 2 0 0
graph 4
v 0 0
v 1 0 1
v 2 1
v 3 0
u 0 1
u 1 2
u 2 3
```

`multi-labeled-path.labels`:

```text
itgm labels 1
[vertex]
0 A
1 B
```

## Other Formats

| Format | Python Read | Python Write | `itgm convert` Name |
| --- | --- | --- | --- |
| [SUBDUE](https://github.com/gromgull/subdue) `.g` | `read_subdue` | `write_subdue` | `subdue` |
| gSpan / FSG transactions | `read_gspan` | `write_gspan` | `gspan` |
| Edge lists ([SNAP](https://snap.stanford.edu/data/), [KONECT](http://konect.cc/)) | `read_edgelist` | `write_edgelist` | `edgelist` |
| [TU Dortmund datasets](https://chrsmrrs.github.io/datasets/) (MUTAG, PROTEINS, ...) | `read_tudataset` | | `tu` |
| [networkx](https://networkx.org/) `Graph`, `DiGraph`, `MultiGraph`, `MultiDiGraph` | `from_networkx` | `to_networkx` | |
| GraphML, GML (through networkx) | | | `graphml`, `gml` |

Readers number label names in order of first appearance and return them in the
dataset's label maps; writers use the dataset's label maps for names.

```pycon
>>> from itgm.io import read_subdue, write_subdue
>>> path = read_dataset(
... 	"docs/examples/labeled-path.itgm", labels="docs/examples/labeled-path.labels"
... )
>>> write_subdue(path, "labeled-path.g")
>>> read_subdue("labeled-path.g") == path
True
```

The networkx converters need
`pip install "itgm[networkx] @ git+https://github.com/jagraves21/ITGM.git"`.
Formats that networkx reads, such as GraphML, GML and Pajek, go through it:

```python
import networkx as nx
from itgm.io import from_networkx

data = from_networkx(nx.read_graphml("graph.graphml"), vertex_label="type")
```

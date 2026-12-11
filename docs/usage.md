# Using ITGM

This page shows how to get a graph's codeword and codeword lengths, decode a
codeword back to a graph, and convert graph files, both in Python and with the
`itgm` command-line tools. The examples use the [example graphs](graph-types.md#example-graphs)
in `docs/examples/`, and every codeword matches the table in
[How Graphs Are Encoded](encoding.md#codewords-of-the-example-graphs). Run them
from the repository's root folder.

## The Tools

Installing ITGM (see the [README](../README.md#installation)) installs one
command, `itgm`, with five subcommands. Each subcommand is also installed as its
own command, so `itgm encode` and `itgm-encode` are the same tool.

| Command | Does |
| --- | --- |
| `itgm convert INPUT OUTPUT` | converts between graph formats |
| `itgm info INPUT` | prints the number of graphs, vertices and edges, the alphabets, and the flags of the minimal type |
| `itgm encode INPUT` | prints each graph's codeword |
| `itgm length INPUT` | prints each graph's exact and theoretical codeword lengths |
| `itgm decode CODEWORD...` | decodes codewords back to graphs, and prints or saves them |

`itgm <command> --help` lists a command's options. An input of `-` means
standard input, and an output of `-` means standard output. Errors print
`itgm <command>: error: <message>`; the exit status is 0 on success, 1 for a bad
file, graph or codeword, and 2 for a bad command line. `python -m itgm.cli` runs
the same `itgm` command.

## Getting a Codeword

The [path](graph-types.md#path-a-simple-graph) $a - b - c - d$ is a simple graph.
In Python, read it, build the code for its minimal type and alphabets, and
encode it:

```pycon
>>> from itgm.codes import GraphCode
>>> from itgm.io import read_graph
>>> g = read_graph("docs/examples/path.itgm")
>>> code = GraphCode(g.minimal_type(), g.alphabets)
>>> bits = code.encode(g)
>>> str(bits)
'0110001100011000110110010'
>>> len(bits)
25
```

With the tools, `itgm encode` does the same:

```console
$ itgm encode docs/examples/path.itgm
0110001100011000110110010
```

`--parts` prints each part of the codeword on its own line, named as in
[The Graph Code](encoding.md#the-graph-code). The matrix code's part, `I+`,
holds both the count `01100` and the rank of the ones `0110110010`.

```console
$ itgm encode docs/examples/path.itgm --parts
vertex count           01100
undirected edge count  01100
I+                     011000110110010
```

In Python, `code.parts(g)` gives the same pairs:

```pycon
>>> for name, part in code.parts(g):
... 	print(name, part)
vertex count 01100
undirected edge count 01100
I+ 011000110110010
```

### Label Names

A `.itgm` file holds integer labels; their names live in a `.labels` file. The
tools read `x.labels` beside `x.itgm` when it exists, and `--labels FILE` names
another one. In Python, `read_dataset` takes the label file:

```pycon
>>> from itgm.io import read_dataset
>>> data = read_dataset(
... 	"docs/examples/labeled-mixed.itgm", labels="docs/examples/labeled-mixed.labels"
... )
>>> h = data[0]
>>> code = GraphCode(h.minimal_type(), h.alphabets)
>>> str(code.encode(h))
'011000110001100011000001001110011010110011000111100011010'
```

```console
$ itgm encode docs/examples/labeled-mixed.itgm --parts
vertex count           01100
undirected edge count  01100
directed edge count    01100
I+                     01100000100111001101011001
I-                     100011110
vertex labels          0011
undirected labels      010
directed labels
```

The names do not change the codeword, which sends only the integer labels. The
directed labels take no bits, since that alphabet has one label.

## Codeword Lengths

A codeword's length depends only on counts, so it needs no canonical form and
is fast even on large graphs. The **exact** length is the number of bits; the
**theoretical** length replaces each $\lceil \lg x \rceil$ of a fixed-length or
subset code with $\lg x$ (see [Codeword Lengths](encoding.md#codeword-lengths)).

```pycon
>>> code = GraphCode(g.minimal_type(), g.alphabets)
>>> code.length(g)
25
>>> round(code.length(g, theoretical=True), 3)
24.852
```

```console
$ itgm length docs/examples/path.itgm
exact        25
theoretical  24.852
```

`--exact` or `--theoretical` prints only that number, and `--precision N` sets
the theoretical length's decimal places (3 by default). A file with several
graphs gives one row per graph.

## Choosing the Code

The sender and the receiver must agree on the graph type, the alphabet sizes and
the code settings. By default, `encode` and `length` use the input's minimal
type and alphabets and the default settings. Options change them.

### Graph Type

Each flag turns on one feature of the type. In `encode` and `length` the flags
start from the input's minimal type, so they view the graph as a more general
type; in `decode` they start from a simple graph.

| Flag | Turns On | `GraphType` Field |
| --- | --- | --- |
| `--directed` | directed edges (with undirected edges in the input: mixed) | `directedness` |
| `--mixed` | undirected and directed edges | `directedness` |
| `--hyper` | hyperedges | `hyper` |
| `--multi` | parallel edges | `multi` |
| `--loops` | self-loops | `loops` |
| `--vertex-labels single` or `multi` | vertex labels, or sets of labels | `vertex_labeling` |
| `--undirected-labels single` or `multi` | undirected edge labels | `undirected_labeling` |
| `--directed-labels single` or `multi` | directed edge labels | `directed_labeling` |
| `--general` | everything: the multi-labeled mixed multi-hypergraph with loops | all seven |

`itgm info` prints the flags of a file's minimal type and its alphabets:

```console
$ itgm info docs/examples/labeled-mixed.itgm
graphs     1
vertices   4
edges      3 undirected, 3 directed
alphabets  2,2,1
type       --mixed --vertex-labels single --undirected-labels single --directed-labels single
```

Viewing a graph as a more general type adds a constant number of bits (see
[Views](encoding.md#views)). Viewing the path as mixed adds one bit, and giving
it multi-labeled vertices adds one more:

```console
$ itgm length docs/examples/path.itgm --mixed --vertex-labels multi --exact
27
```

In Python, view the graph with `as_type`; its alphabets then include the new
label:

```pycon
>>> from itgm import Directedness, GraphType, Labeling
>>> t = GraphType(Directedness.MIXED, vertex_labeling=Labeling.MULTI)
>>> gt = g.as_type(t)
>>> GraphCode(t, gt.alphabets).length(gt)
27
```

`--alphabets V,U,D` sets the vertex, undirected edge and directed edge alphabet
sizes, as in the `alphabets` line of a `.itgm` file.

### Code Settings

| Option | Values | `CodeConfig` Field |
| --- | --- | --- |
| `--integer-code` | `delta` (default), `gamma`, `omega` | `integer_code`: `EliasDelta()`, `EliasGamma()`, `EliasOmega()` |
| `--count-code` | `k-n+1` (default), `k`, `k+1` | `count_code`: `KMinusNPlus1()`, `K()`, `KPlus1()` |
| `--canonical` (`encode` only) | `refined` (default), `lexmin` | `canonical_form`: `"refined"`, `"lexmin"` |

With Elias $\gamma$ the path's codeword changes, but not its length, since
$\gamma(4)$ and $\delta(4)$ both take 5 bits:

```console
$ itgm encode docs/examples/path.itgm --integer-code gamma
0010000100001000110110010
$ itgm length docs/examples/path.itgm --integer-code gamma --exact
25
```

```pycon
>>> from itgm.codes import CodeConfig, EliasGamma
>>> gamma = GraphCode(g.minimal_type(), g.alphabets, CodeConfig(integer_code=EliasGamma()))
>>> str(gamma.encode(g))
'0010000100001000110110010'
```

## Decoding a Codeword

The receiver knows the code, so `decode` needs the type flags and `--alphabets`
that the codeword was encoded with, and the same code settings. The path is
simple, with empty alphabets:

```console
$ itgm decode 0110001100011000110110010 --alphabets 0,0,0
itgm graph 1
alphabets 0 0 0
graph 4
u 0 2
u 1 3
u 2 3
```

The decoded graph is the path, with its vertices in canonical order ($a, d, b, c$,
as in the [Worked Example](encoding.md#worked-example)). Spaces in a codeword
are ignored, so the spaced codewords from encoding.md decode as they are. Codewords
can also come from a file, one per line, with `--input FILE`, or from standard
input. Several codewords give a file with several graphs.

`-o FILE` saves the graphs in the format that the file's extension names, and
`--labels FILE` gives them label names:

```console
$ itgm decode 011000110001100011000001001110011010110011000111100011010 --mixed --vertex-labels single --undirected-labels single --directed-labels single --alphabets 2,2,1 --labels docs/examples/labeled-mixed.labels -o decoded.g
$ itgm convert decoded.g - --to subdue
v 1 A
v 2 A
v 3 B
v 4 B
u 1 3 x
u 1 4 y
u 2 4 x
d 1 2 z
d 2 3 z
d 3 4 z
```

In Python, `code.decode` returns the graph, which is isomorphic to the one
encoded:

```pycon
>>> from itgm.codes import is_isomorphic
>>> code = GraphCode(g.minimal_type(), g.alphabets)
>>> decoded = code.decode("0110001100011000110110010")
>>> decoded.num_vertices, [sorted(e.vertices) for e in decoded.edges]
(4, [[0, 2], [1, 3], [2, 3]])
>>> is_isomorphic(decoded, g)
True
```

To save it with label names, put it in a `Dataset` with the label maps:

```pycon
>>> from itgm import Dataset
>>> from itgm.io import write_dataset
>>> code = GraphCode(h.minimal_type(), h.alphabets)
>>> decoded = code.decode(code.encode(h))
>>> write_dataset(
... 	Dataset(decoded, data.label_maps), "decoded.itgm", labels="decoded.labels"
... )
```

## Converting Files

`itgm convert` reads and writes the formats below, chosen from the file
extensions or with `--from` and `--to`. When it writes a `.itgm` file from a
graph with label names, it writes the `.labels` file beside it.

| Format | Extensions | Read | Write |
| --- | --- | --- | --- |
| `itgm` | `.itgm` (names in `.labels`) | yes | yes |
| `subdue` ([SUBDUE](https://github.com/gromgull/subdue)) | `.g` | yes (`--negative` for negative examples) | yes |
| `gspan` (gSpan transactions) | `.gspan` | yes | yes |
| `edgelist` (SNAP, KONECT) | `.edges`, `.tsv`, `.csv` | yes (`--edgelist-directed` for directed edges) | yes |
| `tu` ([TU Dortmund datasets](https://chrsmrrs.github.io/datasets/)) | a folder | yes | no |
| `graphml`, `gml` (through [networkx](https://networkx.org/)) | `.graphml`, `.gml` | yes | yes |

GraphML and GML need networkx (`pip install "itgm[networkx] @ git+https://github.com/jagraves21/ITGM.git"`);
`--vertex-label KEY` and `--edge-label KEY` name the attributes that hold labels.

```console
$ itgm convert docs/examples/labeled-path.itgm labeled-path.g
$ itgm convert labeled-path.g - --to subdue
v 1 A
v 2 B
v 3 A
v 4 B
u 1 2 x
u 2 3 y
u 3 4 x
$ itgm convert labeled-path.g copy.itgm
$ itgm info copy.itgm
graphs     1
vertices   4
edges      3 undirected, 0 directed
alphabets  2,2,0
type       --vertex-labels single --undirected-labels single
```

In Python, the same conversion uses the readers and writers in `itgm.io`:

```pycon
>>> from itgm.io import read_subdue, write_subdue
>>> path_data = read_dataset(
... 	"docs/examples/labeled-path.itgm", labels="docs/examples/labeled-path.labels"
... )
>>> write_subdue(path_data, "labeled-path.g")
>>> read_subdue("labeled-path.g") == path_data
True
```

# Command-Line Tools

Installing ITGM (see the [README](../../README.md#installation)) installs one
command, `itgm`, with five subcommands. Each subcommand is also installed as its
own command, so `itgm encode` and `itgm-encode` are the same tool, and
`python -m itgm.cli` runs `itgm`. The examples use the files in `docs/examples/`
(see [File Formats](file-formats.md#example-graphs)); run them from the
repository's root folder.

| Command | Does |
| --- | --- |
| `itgm convert INPUT OUTPUT` | converts between graph formats |
| `itgm info INPUT` | prints the number of graphs, vertices and edges, the alphabets, and the flags of the minimal type |
| `itgm encode INPUT` | prints each graph's codeword |
| `itgm length INPUT` | prints each graph's exact and theoretical codeword lengths |
| `itgm decode CODEWORD...` | decodes codewords back to graphs, and prints or saves them |

`itgm <command> --help` lists a command's options. An input of `-` means
standard input, and an output of `-` means standard output. A file with several
graphs gives one line or row per graph, and `--graph I` picks one, counting from
0. Errors print `itgm <command>: error: <message>`; the exit status is 0 on
success, 1 for a bad file, graph or codeword, and 2 for a bad command line.

## Getting a Codeword

`itgm encode` prints a graph's codeword as `0`s and `1`s, using the code of the
graph's minimal type and alphabets:

```console
$ itgm encode docs/examples/path.itgm
0110001100011000110110010
```

`--parts` prints each part of the codeword on its own line, named as in
[The Graph Code](../theory/encoding.md#the-graph-code). The matrix code's part,
`I+`, holds both the count `01100` and the rank of the ones `0110110010`.

```console
$ itgm encode docs/examples/path.itgm --parts
vertex count           01100
undirected edge count  01100
I+                     011000110110010
```

A part can be empty: here the directed labels take no bits, since that alphabet
has one label.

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

## Codeword Lengths

`itgm length` prints the exact length in bits and the
[theoretical length](../theory/encoding.md#codeword-lengths), without building
the codeword, so it is fast even on large graphs:

```console
$ itgm length docs/examples/path.itgm
exact        25
theoretical  24.852
```

`--exact` or `--theoretical` prints only that number, and `--precision N` sets
the theoretical length's decimal places (3 by default).

## Choosing the Code

The sender and the receiver must agree on the graph type, the alphabet sizes and
the code settings. By default, `encode` and `length` use the input's minimal
type and alphabets and the default settings; options change them, and `decode`
needs them.

### Graph Type

Each flag turns on one feature of the [graph type](../theory/graph-types.md). In
`encode` and `length` the flags start from the input's minimal type, so they view
the graph as a more general type; in `decode` they start from a simple graph.

| Flag | Turns On |
| --- | --- |
| `--directed` | directed edges; mixed if the input has undirected edges |
| `--mixed` | undirected and directed edges |
| `--hyper` | hyperedges |
| `--multi` | parallel edges |
| `--loops` | self-loops |
| `--vertex-labels single` or `multi` | one label, or a set of labels, on each vertex |
| `--undirected-labels single` or `multi` | the same, on each undirected edge |
| `--directed-labels single` or `multi` | the same, on each directed edge |
| `--general` | all of the above, with every part multi-labeled |

`itgm info` prints the flags of a file's minimal type, and its alphabets:

```console
$ itgm info docs/examples/labeled-mixed.itgm
graphs     1
vertices   4
edges      3 undirected, 3 directed
alphabets  2,2,1
type       --mixed --vertex-labels single --undirected-labels single --directed-labels single
```

Viewing a graph as a more general type adds a
[constant number of bits](../theory/encoding.md#views). Viewing the path as mixed
adds one bit, and giving it multi-labeled vertices adds one more:

```console
$ itgm length docs/examples/path.itgm --mixed --vertex-labels multi --exact
27
```

`--alphabets V,U,D` sets the vertex, undirected edge and directed edge alphabet
sizes, as in the `alphabets` line of a [`.itgm` file](file-formats.md#graph-files).

### Code Settings

| Option | Values | Theory |
| --- | --- | --- |
| `--integer-code` | `delta` (default), `gamma`, `omega` | [Codes for Integers](../theory/encoding.md#codes-for-integers) |
| `--count-code` | `k-n+1` (default), `k`, `k+1` | [Matrix Code](../theory/encoding.md#matrix-code) |
| `--canonical` (`encode` only) | `refined` (default), `lexmin` | [Canonical Forms](../theory/encoding.md#canonical-forms) |

With Elias $\gamma$ the path's codeword changes, but not its length, since
$\gamma(4)$ and $\delta(4)$ both take 5 bits:

```console
$ itgm encode docs/examples/path.itgm --integer-code gamma
0010000100001000110110010
$ itgm length docs/examples/path.itgm --integer-code gamma --exact
25
```

## Decoding a Codeword

`itgm decode` needs the type flags and `--alphabets` that the codeword was
encoded with, and the same code settings. The path is simple, with empty
alphabets:

```console
$ itgm decode 0110001100011000110110010 --alphabets 0,0,0
itgm graph 1
alphabets 0 0 0
graph 4
u 0 2
u 1 3
u 2 3
```

The decoded graph is the path with its vertices in canonical order ($a, d, b, c$,
as in the [Worked Example](../theory/encoding.md#worked-example)). Spaces in a
codeword are ignored. Codewords can also come from a file, one per line, with
`--input FILE`, or from standard input; several codewords give a file with
several graphs.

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

## Converting Files

`itgm convert` reads and writes the [formats](file-formats.md) below, chosen
from the file extensions or with `--from` and `--to`. When it writes a `.itgm`
file from a graph with label names, it writes the `.labels` file beside it; when
it reads `x.itgm`, it reads `x.labels` if it exists, and `--labels FILE` names
another one.

| Name | Extensions | Read Options |
| --- | --- | --- |
| `itgm` | `.itgm` | `--labels FILE` |
| `subdue` | `.g` | `--negative` for the negative examples |
| `gspan` | `.gspan` | |
| `edgelist` | `.edges`, `.tsv`, `.csv` | `--edgelist-directed` for directed edges |
| `tu` (read only) | a folder | |
| `graphml`, `gml` (need networkx) | `.graphml`, `.gml` | `--vertex-label KEY`, `--edge-label KEY` |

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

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
$ itgm encode docs/examples/graph/graph.itgm
0111001110011100100001000010110110111101
```

`--parts` prints each part of the codeword on its own line, named as in
[The Graph Code](../theory/encoding.md#the-graph-code). The matrix code's part,
`I+`, holds both the count `01110` and the rank of the ones
`0100001000010110110111101`.

```console
$ itgm encode docs/examples/graph/graph.itgm --parts
vertex count           01110
undirected edge count  01110
I+                     011100100001000010110110111101
```

A part can be empty: here the undirected edge labels take no bits, since that
alphabet has one label.

```console
$ itgm encode docs/examples/toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.itgm --parts
vertex count           00100000
undirected edge count  00100101
I+                     00100101000010100001111010110011011001010010110011010100000011011110000101010111100
vertex labels          010111001010100001101001110010110110101011011011111011111110001110101111001100010011100111101001110100010110
undirected labels
```

## Codeword Lengths

`itgm length` prints the exact length in bits and the
[theoretical length](../theory/encoding.md#codeword-lengths), without building
the codeword, so it is fast even on large graphs:

```console
$ itgm length docs/examples/graph/graph.itgm
exact        40
theoretical  39.841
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
$ itgm info docs/examples/multigraph-labeling/multigraph-labeling.itgm
graphs     1
vertices   4
edges      7 undirected, 0 directed
alphabets  3,5,0
type       --multi --vertex-labels single --undirected-labels single
```

Viewing a graph as a more general type adds a
[constant number of bits](../theory/encoding.md#views). Viewing `graph` as mixed
adds one bit, and giving it multi-labeled vertices adds one more:

```console
$ itgm length docs/examples/graph/graph.itgm --mixed --vertex-labels multi --exact
42
```

`--alphabets V,U,D` sets the vertex, undirected edge and directed edge alphabet
sizes, as in the `alphabets` line of a [`.itgm` file](file-formats.md#graph-files).

### Code Settings

| Option | Values | Theory |
| --- | --- | --- |
| `--integer-code` | `delta` (default), `gamma`, `omega` | [Codes for Integers](../theory/encoding.md#codes-for-integers) |
| `--count-code` | `k-n+1` (default), `k`, `k+1` | [Matrix Code](../theory/encoding.md#matrix-code) |
| `--canonical` (`encode` only) | `refined` (default), `lexmin` | [Canonical Forms](../theory/encoding.md#canonical-forms) |

With Elias $\gamma$ the codeword of `graph` changes, but not its length, since
$\gamma(6)$ and $\delta(6)$ both take 5 bits:

```console
$ itgm encode docs/examples/graph/graph.itgm --integer-code gamma
0011000110001100100001000010110110111101
$ itgm length docs/examples/graph/graph.itgm --integer-code gamma --exact
40
```

## Decoding a Codeword

`itgm decode` needs the type flags and `--alphabets` that the codeword was
encoded with, and the same code settings. The simple graph `graph` has
empty alphabets:

```console
$ itgm decode 0111001110011100100001000010110110111101 --alphabets 0,0,0
itgm graph 1
alphabets 0 0 0
graph 6
u 0 1
u 2 5
u 3 4
u 3 5
u 4 5
```

The decoded graph is `graph` with its vertices in canonical order
($e, f, a, c, d, b$, as in the
[Worked Example](../theory/encoding.md#worked-example)). Spaces in a codeword
are ignored. Codewords can also come from a file, one per line, with
`--input FILE`, or from standard input; several codewords give a file with
several graphs.

`-o FILE` saves the graphs in the format that the file's extension names, and
`--labels FILE` gives them label names:

```console
$ itgm decode 0110000100000001000000001000011100101101111010000000110000010001001011000100 --multi --vertex-labels single --undirected-labels single --alphabets 3,5,0 --labels docs/examples/multigraph-labeling/multigraph-labeling.labels -o decoded.g
$ itgm convert decoded.g - --to subdue
v 1 α
v 2 α
v 3 β
v 4 γ
u 1 3 ζ
u 1 3 ρ
u 1 4 ξ
u 2 3 ξ
u 2 3 τ
u 2 4 ζ
u 3 4 ω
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
| `graphml`, `gml` (Python tools only; need networkx) | `.graphml`, `.gml` | `--vertex-label KEY`, `--edge-label KEY` |

```console
$ itgm convert docs/examples/multigraph-labeling/multigraph-labeling.itgm labeled.g
$ itgm convert labeled.g - --to subdue
v 1 α
v 2 β
v 3 γ
v 4 α
u 1 2 ζ
u 1 2 ρ
u 1 3 ξ
u 2 3 ω
u 2 4 τ
u 2 4 ξ
u 3 4 ζ
$ itgm convert labeled.g copy.itgm
$ itgm info copy.itgm
graphs     1
vertices   4
edges      7 undirected, 0 directed
alphabets  3,5,0
type       --multi --vertex-labels single --undirected-labels single
```

## The C++ Tools

Building the C++ library (see [Using ITGM in C++](cpp.md#building-and-installing))
also builds C++ versions of the same commands, `itgm` and `itgm-<command>`, in
the build folder. They take the same options and print the same output, byte for
byte, as the Python tools; the examples on this page give the same results with
either. The one difference is that the C++ tools do not read or write GraphML and
GML, which go through networkx: convert those files with the Python tools.

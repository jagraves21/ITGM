# Command-Line Tools

Installing ITGM (see the [README](../../README.md#installation)) installs one
command, `itgm`, with eleven subcommands. Each subcommand is also installed as its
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
| `itgm score DATA PATTERN` | prints how well a pattern compresses a data graph |
| `itgm compress DATA PATTERN` | prints the codeword of a data graph compressed by a pattern |
| `itgm decompress CODEWORD... --pattern FILE` | rebuilds data graphs from lossless compressed codewords |
| `itgm instances DATA PATTERN` | prints every instance of a pattern in a data graph |
| `itgm mine DATA` | finds the patterns that compress a data graph best |
| `itgm results ACTION FOLDER` | reads the results that `itgm mine` saved |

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

## Scoring a Pattern

`itgm score DATA PATTERN` prints the
[MDL score](../theory/compression.md) of a pattern $H$ in a data graph $D$: the
bits to send the pattern, $L(H)$, plus the bits to send the data compressed by the
pattern's instances, $L(D \mid H)$. The ratio is the total over $L(D)$, the bits to
send the data by itself, so a ratio below 1 means that the pattern compresses the
data:

```console
$ itgm score docs/examples/compression-data/compression-data.itgm docs/examples/compression-pattern/compression-pattern.itgm
instances  2 of 3 (best set)
L(H)       51
L(D|H)     83
total      134
L(D)       201
ratio      0.667
```

The tool finds every instance of the pattern, here 3, and
[chooses](../theory/compression.md#choosing-the-instances) disjoint ones that make
$L(D \mid H)$ short, here 2. In brackets is how: `best set` is proven to be the
best, and `greedy` or `swaps` names the method that found the set.

`--mode` picks the [compression mode](../theory/compression.md#choosing-a-mode):
`lossless` (the default), `lossless-ports`, `collapsing` or `non-collapsing`.
`--mode all` compares them:

```console
$ itgm score docs/examples/compression-data/compression-data.itgm docs/examples/compression-pattern/compression-pattern.itgm --mode all
mode            instances  L(H)  L(D|H)  total  L(D)  ratio
collapsing      2 of 3     51    57      108    201   0.537
non-collapsing  2 of 3     51    72      123    201   0.612
lossless        2 of 3     51    83      134    201   0.667
lossless-ports  2 of 3     51    114     165    201   0.821
```

A pattern file with several graphs gives one row per pattern, to compare
patterns, and `--pattern-graph I` picks one. `--theoretical` chooses the instances
by theoretical lengths and prints those.

The pattern is sent with the data's code, which is
[chosen](#choosing-the-code) as in `encode`.

### Collections of Graphs

If the data file has several graphs, they are scored together, as one
[collection](../theory/compression.md#collections-of-graphs), and `--graph I` picks
one of them instead. This makes a collection of four small graphs, of which two hold
the complete graph on 4 vertices, and scores that pattern:

```console
$ itgm decode 001000010010011100100111000010011110111111100111010011100101010001111000011110000100010100110100011000110101000110100 0111101111011110010101010100011111011011111100100 0111100100010001000100010100001011110110100100111111010101101100101110001 0111001110011100100010111111100010110110 --alphabets 0,0,0 -o four.itgm
$ itgm decode 0110001111011110001000000100110101010 --alphabets 0,0,0 -o k4.itgm
$ itgm score four.itgm k4.itgm
instances   3 of 3 (best set)
graphs      2 of 4
compressed  2
L(H)        37
L(D|H)      149
total       186
L(D)        279
ratio       0.667
```

`graphs` tells how many of the graphs have the pattern, and `compressed` how many are
compressed by it. The others are sent as they are, because compressing them would make
them longer; $L(D \mid H)$ includes a short
[list](../theory/compression.md#listing-the-compressed-graphs) of the compressed ones.

The graphs may be of different types. All are encoded as the
[most specific type](../theory/compression.md#one-type-for-every-graph) that every one
of them can be expressed as, which `itgm info` prints. The one thing that cannot differ
is whether the vertices, or the edges of one kind, have labels.

The other commands on this page that take a pattern work on collections too:
`compress` prints one codeword for all the graphs, `decompress` rebuilds them when
`--graphs` says how many there are, and `instances` prints the instances in each
graph. `mine` [finds the patterns](mining.md#collections-of-graphs) that compress a
collection best.

### Label Names

When both files have label names, the pattern's labels are matched to the data's
by name, so the two files may number them differently, as SUBDUE and gSpan files
do. Otherwise labels are matched by number. `--pattern-from` and
`--pattern-labels` are `--from` and `--labels` for the pattern file.

### Instances

`itgm instances` prints every instance as an
[instance file](file-formats.md#instance-files):

```console
$ itgm instances docs/examples/compression-data/compression-data.itgm docs/examples/compression-pattern/compression-pattern.itgm
itgm instances 1
i 0 1 2 3 : 1 2 3 4
i 4 5 2 3 : 6 5 7 4
i 7 8 9 10 : 10 11 12 13
```

These options of `score` and `compress` control which instances are used:

| Option | Does |
| --- | --- |
| `--instances FILE` | reads the instances from an instance file instead of finding them |
| `--max-instances N` | stops with an error if the pattern has more than `N` instances (1,000,000 by default) |
| `--method` | how to choose: `auto` (default), `greedy`, `swaps` or `exact` |
| `--objective` | `length` (default) for the shortest $L(D \mid H)$, or `size` for the most instances |
| `--limit N` | how many steps the exact search may take, in each graph of a collection |
| `--no-select` | uses every instance, which must not overlap |
| `--save-instances FILE` | writes the instances used to an instance file |

## Compressing and Decompressing

`itgm compress DATA PATTERN` prints the codeword of the compressed graph. Its
length is the $L(D \mid H)$ that `score` prints:

```console
$ itgm compress docs/examples/compression-data/compression-data.itgm docs/examples/compression-pattern/compression-pattern.itgm
01101010001110101111100110100001100100000100001011100001111011000001101001010110001
```

`--save-graph FILE` also saves the compressed graph, in the format that the file's
extension names. Each instance is one vertex labeled `Λ`:

```console
$ itgm compress docs/examples/compression-data/compression-data.itgm docs/examples/compression-pattern/compression-pattern.itgm --mode collapsing --save-graph compressed.g
011011011011011011000001110001100101000101100011110000001
$ itgm convert compressed.g - --to subdue
v 1 α
v 2 β
v 3 γ
v 4 Λ
v 5 Λ
d 1 2 σ
d 1 4 σ
d 2 4 τ
d 3 5 ω
```

With `lossless-ports`, the new labels are `bridge` for bridge vertices, `port:x`,
`tail:x` and `head:x` for the [ports](../theory/compression.md#port-labels) of
pattern vertex $x$, `edge:k` for pattern edge $k$, and `label:NAME` for copies of
vertex labels.

`itgm decompress` rebuilds the data from a codeword of a lossless mode. As with
`decode`, the codeword does not carry its settings: give the pattern, the data's
type flags and `--alphabets` (from `itgm info`), and the `--mode` and code settings
used to compress:

```console
$ itgm info docs/examples/compression-data/compression-data.itgm
graphs     1
vertices   11
edges      1 undirected, 13 directed
alphabets  3,1,3
type       --mixed --vertex-labels single --undirected-labels single --directed-labels single
$ itgm decompress 01101010001110101111100110100001100100000100001011100001111011000001101001010110001 --pattern docs/examples/compression-pattern/compression-pattern.itgm --mixed --vertex-labels single --undirected-labels single --directed-labels single --alphabets 3,1,3
itgm graph 1
alphabets 3 1 3
graph 11
v 0 0
v 1 1
v 2 2
v 3 0
v 4 1
v 5 2
v 6 0
v 7 0
v 8 1
v 9 2
v 10 0
d 3 -> 4 : 0
d 3 -> 5 : 0
d 4 -> 6 : 1
d 5 -> 6 : 1
d 7 -> 8 : 0
d 7 -> 9 : 0
d 8 -> 10 : 1
d 9 -> 10 : 1
u 3 6 : 0
d 0 -> 1 : 0
d 0 -> 5 : 0
d 1 -> 6 : 1
d 2 -> 7 : 2
d 2 -> 8 : 2
```

The rebuilt graph is the data with its vertices in another order. Codewords are
read, and graphs saved, as in `decode`. If the pattern is not a `.itgm` file, its
label names also need `--labels FILE` with the data's names.

## Finding Patterns

`itgm mine` finds the patterns that compress a data graph best, and `itgm results` reads
the folders it saves. [Finding Patterns](mining.md) describes both.

A separate command, `itgad`, reads such a folder too, and looks for the places that almost
follow the best pattern. [Finding Anomalies](anomalies.md) describes it.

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
also builds C++ versions of every command, as `itgm`, `itgm-<command>` and `itgad`, in the
build folder. They take the same options and print the same output, byte for byte, as the
Python tools; the examples on this page give the same results with either. The results
folders are the same too, so either can read or resume a search that the other started.
With `itgm mine --theoretical`, the last digits of a length can differ.
The C++ tools do not read or write GraphML and GML, which go through networkx:
convert those files with the Python tools.

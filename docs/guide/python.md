# Using ITGM in Python

This page shows the `itgm` library: building graphs, describing their types,
getting, measuring and decoding codewords, and finding a
pattern's instances and compressing a graph by them. The examples use the
[example graphs](../theory/graph-types.md#example-graphs), whose files are in
`docs/examples/` (see [File Formats](file-formats.md#example-graphs)); run them
from the repository's root folder. [Theory](../theory/) explains the codes
themselves, but nothing here needs it.

## Graphs

Every graph is an immutable `Graph`, built with a `GraphBuilder`. Vertices are
$0, 1, \ldots, n - 1$; an undirected edge is a set of vertices, and a directed
edge is a pair (tail, head) of vertex sets. Labels are small integers
$0, 1, 2, \ldots$, one alphabet each for vertices, undirected edges and directed
edges, and a `LabelMap` can give them names.

```pycon
>>> from itgm import Dataset, GraphBuilder, LabelMap, LabelMaps
>>> b = GraphBuilder()
>>> c, h1, h2 = b.add_vertex(0), b.add_vertex(1), b.add_vertex(1)
>>> b.add_edge([c, h1]), b.add_edge([c, h2])  # edge numbers
(0, 1)
>>> mol = b.build()
>>> mol.num_vertices, len(mol.edges)
(3, 2)
>>> data = Dataset(mol, LabelMaps(vertex=LabelMap(["C", "H"])))
```

A `Dataset` holds one graph or a list of graphs that share alphabets, together
with their label maps. The readers in `itgm.io` return datasets; see
[File Formats](file-formats.md).

## Graph Types

A `GraphType` describes a [graph type](../theory/graph-types.md) with seven
flags. The defaults give a simple graph.

| Field | Values | Allows |
| --- | --- | --- |
| `directedness` | `Directedness.UNDIRECTED`, `DIRECTED`, `MIXED` | undirected edges, directed edges, or both |
| `hyper` | `False`, `True` | [hyperedges](../theory/graph-types.md#hypergraphs) |
| `multi` | `False`, `True` | [parallel edges](../theory/graph-types.md#multigraphs) (labels are ignored when comparing edges) |
| `loops` | `False`, `True` | [self-loops](../theory/graph-types.md#self-loops) |
| `vertex_labeling` | `Labeling.NONE`, `SINGLE`, `MULTI` | no labels, one label, or a set of labels on each vertex |
| `undirected_labeling` | `Labeling.NONE`, `SINGLE`, `MULTI` | the same, for undirected edges |
| `directed_labeling` | `Labeling.NONE`, `SINGLE`, `MULTI` | the same, for directed edges |

`GraphType.simple()` and `GraphType.general()` give the two ends. A graph's
`minimal_type()` is the most restrictive type it fits, `validate(t)` checks it
against a type, and `as_type(t)` views it as a more general type; an unlabeled
part then gets the label $0$ on every element.

```pycon
>>> from itgm import Directedness, GraphType, Labeling
>>> mol.minimal_type() == GraphType(vertex_labeling=Labeling.SINGLE)
True
>>> mol.minimal_type() <= GraphType.general()
True
```

## Getting a Codeword

A `GraphCode` is the code for one graph type, one set of alphabet sizes and one
`CodeConfig`: the things the sender and the receiver
[agree on in advance](../theory/encoding.md#notation). For the
simple graph [`graph`](../theory/graph-types.md#graph-a-simple-graph):

```pycon
>>> from itgm.codes import GraphCode
>>> from itgm.io import read_graph
>>> g = read_graph("docs/examples/graph/graph.itgm")
>>> code = GraphCode(g.minimal_type(), g.alphabets)
>>> bits = code.encode(g)
>>> str(bits)
'0111001110011100100001000010110110111101'
>>> len(bits)
40
```

`encode` returns `Bits`; `str` gives the codeword as `0`s and `1`s. `parts`
gives the codeword split into the parts of
[the graph code](../theory/encoding.md#the-graph-code):

```pycon
>>> for name, part in code.parts(g):
... 	print(name, part)
vertex count 01110
undirected edge count 01110
I+ 011100100001000010110110111101
```

For a graph with label names, read it with its `.labels` file. The names do not
change the codeword, which sends only the integer labels:

```pycon
>>> from itgm.io import read_dataset
>>> data = read_dataset(
... 	"docs/examples/multigraph-labeling/multigraph-labeling.itgm",
... 	labels="docs/examples/multigraph-labeling/multigraph-labeling.labels",
... )
>>> h = data[0]
>>> str(GraphCode(h.minimal_type(), h.alphabets).encode(h))
'0110000100000001000000001000011100101101111010000000110000010001001011000100'
```

`itgm.codes.encode(g)` is a shortcut for the code of `g`'s minimal type and
alphabets.

## Codeword Lengths

Lengths depend only on counts, so they need no canonical form and are fast even
on large graphs. `length` gives the exact length in bits, or the
[theoretical length](../theory/encoding.md#codeword-lengths) with
`theoretical=True`:

```pycon
>>> code.length(g)
40
>>> round(code.length(g, theoretical=True), 3)
39.841
```

## Choosing the Code

### Code Settings

`CodeConfig` holds the choices that can be swapped:

| Field | Options | Theory |
| --- | --- | --- |
| `integer_code` | `EliasDelta()` (default), `EliasGamma()`, `EliasOmega()` | [Codes for Integers](../theory/encoding.md#codes-for-integers) |
| `count_code` | `KMinusNPlus1()` (default), `K()`, `KPlus1()` | [Matrix Code](../theory/encoding.md#matrix-code) |
| `canonical_form` | `"refined"` (default), `"lexmin"` (small graphs only) | [Canonical Forms](../theory/encoding.md#canonical-forms) |

```pycon
>>> from itgm.codes import CodeConfig, EliasGamma
>>> gamma = GraphCode(g.minimal_type(), g.alphabets, CodeConfig(integer_code=EliasGamma()))
>>> str(gamma.encode(g))
'0011000110001100100001000010110110111101'
```

The codeword changes but its length does not, since $\gamma(6)$ and $\delta(6)$
both take 5 bits.

### Viewing a Graph as Another Type

To encode a graph as a more general type, view it with `as_type`; its alphabets
then include the new labels. The length grows by a
[constant](../theory/encoding.md#views) that `view_offset` gives:

```pycon
>>> from itgm.codes import view_offset
>>> t = GraphType(Directedness.MIXED, vertex_labeling=Labeling.MULTI)
>>> gt = g.as_type(t)
>>> GraphCode(t, gt.alphabets).length(gt)
42
>>> view_offset(g.minimal_type(), t)
2
```

## Decoding a Codeword

`decode` takes the codeword as `Bits` or a string, and returns the graph with its
vertices and edges in canonical order. It is isomorphic to the graph encoded:

```pycon
>>> from itgm.codes import is_isomorphic
>>> decoded = code.decode("0111001110011100100001000010110110111101")
>>> decoded.num_vertices, [sorted(e.vertices) for e in decoded.edges]
(6, [[0, 1], [2, 5], [3, 4], [3, 5], [4, 5]])
>>> is_isomorphic(decoded, g)
True
```

A codeword that runs out early, has bits left over, or describes a graph
outside the code's type raises `itgm.errors.DecodeError`. To save a decoded graph
with label names, put it in a `Dataset` with the label maps:

```pycon
>>> from itgm.io import write_dataset
>>> code = GraphCode(h.minimal_type(), h.alphabets)
>>> decoded = code.decode(code.encode(h))
>>> write_dataset(
... 	Dataset(decoded, data.label_maps), "decoded.itgm", labels="decoded.labels"
... )
```

`is_isomorphic(g, h)` and `canonical_graph(g)` reuse the canonical form outside
the code.

## Compressing a Graph

`itgm.compression` scores a pattern by the
[MDL principle](../theory/compression.md): $L(H) + L(D \mid H)$, the bits to
send the pattern plus the bits to send the data graph compressed by the
pattern's instances. An `Instance` names the data vertices that play the
pattern's vertices, in order, and the data edges that play its edges. Here the
pattern [`compression-pattern`](../examples/compression-pattern/) has two
instances in [`compression-data`](../examples/compression-data/):

```pycon
>>> from itgm.compression import Instance, compress, compressed_length, mdl_score
>>> data = read_graph("docs/examples/compression-data/compression-data.itgm")
>>> pattern = read_graph("docs/examples/compression-pattern/compression-pattern.itgm")
>>> instances = [
... 	Instance([0, 1, 2, 3], [1, 2, 3, 4]),
... 	Instance([7, 8, 9, 10], [10, 11, 12, 13]),
... ]
>>> for mode in ("collapsing", "non-collapsing", "lossless", "lossless-ports"):
... 	print(mode, mdl_score(data, pattern, instances, mode))
collapsing Score(pattern=51, data=57, uncompressed=201)
non-collapsing Score(pattern=51, data=72, uncompressed=201)
lossless Score(pattern=51, data=83, uncompressed=201)
lossless-ports Score(pattern=51, data=114, uncompressed=201)
```

The instances may not share vertices or edges, and `check_instances` says why
they are rejected. With `check=False`, which is faster, the caller promises that they
are right: only their numbers of vertices and edges and the range of these are
checked. The [three modes](../theory/compression.md#choosing-a-mode)
differ in what they keep: collapsing compression replaces each instance by one
vertex, non-collapsing compression keeps every edge, and lossless compression
(the default) also sends where each edge was attached, so the data graph can be
rebuilt. `lossless-ports` is lossless too, but writes where each edge was
attached into the compressed graph's labels
([port labels](../theory/compression.md#port-labels)). `compressed_length` is `L(D | H)` alone, and only counts; `compress`
builds the compressed graph:

```pycon
>>> compressed_length(data, pattern, instances)
83
>>> c = compress(data, pattern, instances)
>>> c.graph.num_vertices, len(c.graph.edges)
(5, 6)
>>> is_isomorphic(c.decompress(), data)
True
```

`encode_compressed` writes the codeword ($83$ bits here) and
`decode_compressed` rebuilds the data graph from it, given the pattern and the
data graph's type and alphabets:

```pycon
>>> from itgm.compression import decode_compressed, encode_compressed
>>> bits = encode_compressed(c)
>>> len(bits)
83
>>> decoded = decode_compressed(bits, pattern, data.minimal_type(), data.alphabets)
>>> is_isomorphic(decoded, data)
True
```

### Finding and Choosing Instances

`find_instances` finds every instance of a pattern. The pattern above has three:

```pycon
>>> from itgm.compression import find_instances
>>> for instance in find_instances(data, pattern):
... 	print(instance)
Instance(vertices=[0, 1, 2, 3], edges=[1, 2, 3, 4])
Instance(vertices=[4, 5, 2, 3], edges=[6, 5, 7, 4])
Instance(vertices=[7, 8, 9, 10], edges=[10, 11, 12, 13])
```

A symmetric pattern can be laid over the same vertices and edges in several ways.
They count as one instance, except in multi-labeled data, where the ways can
differ in length and all are returned. There can be very many instances, so it
raises a `CompressionError` when there are more than `limit` (1,000,000 by
default). `complete_instance(data, pattern, vertices)` fills in the edges of an
instance whose vertices are known.

The pattern's labels must be numbered as the data's are. When the two come from
files that number label names in their own order, such as SUBDUE files,
`match_labels` from `itgm.graphs` renumbers the pattern's labels by name:

```pycon
>>> from itgm.graphs import match_labels
>>> folder = "docs/examples/compression-"
>>> d = read_dataset(
... 	folder + "data/compression-data.itgm", folder + "data/compression-data.labels"
... )
>>> h = read_dataset(
... 	folder + "pattern/compression-pattern.itgm",
... 	folder + "pattern/compression-pattern.labels",
... )
>>> match_labels(h, d.alphabets, d.label_maps)[0] == pattern
True
```

Instances found in a graph often overlap. `select_instances` picks the ones to
compress by, so that $L(D \mid H)$ is as short as possible. Here two triangles
share vertex 2, and a third stands apart:

```pycon
>>> from itgm import Graph, UndirectedEdge
>>> from itgm.compression import select_instances
>>> pairs = [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (2, 4), (4, 5)]
>>> pairs += [(5, 6), (6, 7), (5, 7)]
>>> chain = Graph(8, [UndirectedEdge(pair) for pair in pairs])
>>> triangle = Graph(3, [UndirectedEdge(pair) for pair in [(0, 1), (1, 2), (0, 2)]])
>>> found = find_instances(chain, triangle)
>>> len(found)
3
>>> chosen = select_instances(chain, triangle, found)
>>> chosen.instances
(Instance(vertices=[0, 1, 2], edges=[0, 1, 2]), Instance(vertices=[5, 6, 7], edges=[7, 8, 9]))
>>> chosen.length, chosen.method.value, chosen.optimal
(39, 'exact', True)
```

By default it finds a best set when that takes little work and a good one
otherwise; `optimal` says which. `method` picks a search (`"greedy"`, `"swaps"`,
`"exact"` or `"auto"`), and `objective="size"` asks for the most instances instead
of the shortest length. See
[Choosing the Instances](../theory/compression.md#choosing-the-instances).

### Compressing a Collection

A collection is a list of graphs, or a `Dataset` of several, with shared alphabets. The
functions for it have the same arguments as those for one graph, with a list of
instances for each graph. The graphs may be of different types: all are encoded as
the most specific type that every one of them can be expressed as, which is
`Dataset.minimal_type()`. Here only the first and third graphs have a triangle, so only
these are compressed:

```pycon
>>> from itgm.compression import collection_score, find_in_collection
>>> from itgm.compression import select_in_collection
>>> def simple(n, pairs):
... 	return Graph(n, [UndirectedEdge(pair) for pair in pairs])
>>> path = simple(7, [(i, i + 1) for i in range(6)])
>>> star = simple(6, [(0, i) for i in range(1, 6)])
>>> graphs = [chain, path, chain, star]
>>> found = find_in_collection(graphs, triangle)
>>> [len(instances) for instances in found]
[3, 0, 3, 0]
>>> s = select_in_collection(graphs, triangle, found)
>>> s.compressed, s.length
((0, 2), 173)
>>> collection_score(graphs, triangle, s.instances, s.compressed)
Score(pattern=21, data=173, uncompressed=261)
```

Which graphs are compressed is part of the codeword, as a
[list](../theory/compression.md#listing-the-compressed-graphs), which nearly always takes
fewer bits than compressing every graph or marking each one. `encode_collection` writes
the codeword, and `decode_collection` rebuilds the graphs when it is told how many
there are:

```pycon
>>> from itgm.compression import decode_collection, encode_collection
>>> bits = encode_collection(graphs, triangle, s.instances, s.compressed)
>>> len(bits) == s.length
True
>>> t = Dataset(graphs).minimal_type()
>>> back = decode_collection(bits, 4, triangle, t, chain.alphabets)
>>> [is_isomorphic(a, b) for a, b in zip(back, graphs)]
[True, True, True, True]
```

`itgm.mining` finds the patterns themselves; see [Finding Patterns](mining.md#in-python).

## Backends

When the C++ extension was built (see the
[README](../../README.md#installation)), `itgm.backend` is `"cpp"` and the
expensive work runs in the C++ library: the canonical form and
`is_isomorphic`, encoding, decoding, codeword lengths, the ranks of subsets,
`find_instances`, `select_instances`, `compressed_length`, `mdl_score`, and the search
of `mine` and `Miner`.
Everything else, and the whole API, stays the same Python; results, codewords and
error messages are identical on both backends. Building and rebuilding graphs, with
`compress` and `decompress`, also stays in Python.

A graph is copied to C++ the first time it is used and the copy is kept with
the graph, so later calls on the same graph skip that step. Long C++
computations release Python's global interpreter lock, so threads can run them
in parallel, and Ctrl-C stops them.

A search in C++ still calls your own functions in Python (see
[Your Own Functions](mining.md#your-own-functions)), and it finds the same patterns, in
the same order, as the one in Python. In memory, its instance lists stay in C++. With a
results folder, Python reads and writes the files, so a run can be started with one
backend and resumed with the other. Calling a function takes some time for each
pattern, above all to make the Python copy of its graph.

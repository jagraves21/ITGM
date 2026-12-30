# Example Graphs

The example graphs used throughout the documentation. Each folder holds the
graph (`.itgm`), its label names (`.labels`) if it has any, and its picture
(`.svg`, drawn from `.tex`).
[Graph Types](../theory/graph-types.md#example-graphs) defines each graph, except
the `compression-*` graphs, which
[Graph Compression](../theory/compression.md#the-example) defines, and `orders`, which is in
[Anomalies](../theory/anomalies.md#example).
[How Graphs Are Encoded](../theory/encoding.md#codewords-of-the-example-graphs)
gives the codeword of each graph.

## [`graph`](graph/): A Simple Graph

![graph](graph/graph.svg)

## [`directed-graph`](directed-graph/): A Directed Graph

![directed-graph](directed-graph/directed-graph.svg)

## [`mixed-graph`](mixed-graph/): A Mixed Graph

![mixed-graph](mixed-graph/mixed-graph.svg)

## [`hypergraph-encoding`](hypergraph-encoding/): A Hypergraph with a Loop

![hypergraph-encoding](hypergraph-encoding/hypergraph-encoding.svg)

## [`multigraph`](multigraph/): A Directed Multigraph

![multigraph](multigraph/multigraph.svg)

## [`graph-labeling`](graph-labeling/): A Labeled Graph

![graph-labeling](graph-labeling/graph-labeling.svg)

## [`multigraph-labeling`](multigraph-labeling/): A Labeled Multigraph

![multigraph-labeling](multigraph-labeling/multigraph-labeling.svg)

## [`toy-labeled-graph`](toy-labeled-graph/): A Labeled Graph of People

![toy-labeled-graph](toy-labeled-graph/toy-labeled-graph.svg)

## [`toy-multi-labeled-graph-pattern`](toy-multi-labeled-graph-pattern/): A Multi-Labeled Graph

![toy-multi-labeled-graph-pattern](toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.svg)

## [`molecules`](molecules/): A Collection of Graphs

![molecules](molecules/molecules.svg)

## [`compression-data`](compression-data/): A Graph to Compress

![compression-data](compression-data/compression-data.svg)

## [`compression-pattern`](compression-pattern/): A Pattern

![compression-pattern](compression-pattern/compression-pattern.svg)

## [`compression-collapsing`](compression-collapsing/): Collapsing Compression

![compression-collapsing](compression-collapsing/compression-collapsing.svg)

## [`compression-non-collapsing`](compression-non-collapsing/): Non-Collapsing Compression

![compression-non-collapsing](compression-non-collapsing/compression-non-collapsing.svg)

## [`orders`](orders/): Orders with Anomalies

![orders](orders/orders.svg)

## Pictures

`render.sh` draws each `<name>/<name>.tex` to `<name>/<name>.svg` with LaTeX and
dvisvgm; every figure loads the shared `preamble.tex`. When a push changes any of
them, the Render Example Figures workflow runs it and commits the SVGs.

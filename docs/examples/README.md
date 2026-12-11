# Example Graphs

The example graphs used throughout the documentation. Each folder holds the
graph (`.itgm`), its label names (`.labels`) if it has any, and its picture
(`.svg`, drawn from `.tex`).
[Graph Types](../theory/graph-types.md#example-graphs) defines each graph, and
[How Graphs Are Encoded](../theory/encoding.md#codewords-of-the-example-graphs)
gives its codeword.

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

## [`toy-multi-labeled-graph-pattern`](toy-multi-labeled-graph-pattern/): A Multi-Labeled Graph

![toy-multi-labeled-graph-pattern](toy-multi-labeled-graph-pattern/toy-multi-labeled-graph-pattern.svg)

## Pictures

`render.sh` draws each `<name>/<name>.tex` to `<name>/<name>.svg` with LaTeX and
dvisvgm; every figure loads the shared `preamble.tex`. When a push changes any of
them, the Render Example Figures workflow runs it and commits the SVGs.

# Documentation

ITGM finds the patterns that describe a graph in the fewest bits. The documentation is
in three folders:

- [**`guide/`**](guide/) shows how to use ITGM: the command-line tools, the Python and
  C++ libraries, and the files they read and write. It is the place to start if you want
  to encode, compress or mine a graph, or find what is unusual in it. Everything in it can be used without the theory.
- [**`theory/`**](theory/) explains what ITGM computes and why: the kinds of graphs, the
  codes that turn them into bits, compressing a graph by a pattern, the search for
  the best patterns, and finding what almost follows them. It has the definitions and
  proofs, and the experiments behind the defaults.
- [**`examples/`**](examples/) holds the small graphs that both of the others use, each
  with its file, its label names if it has any, and a picture. The commands in the guide
  run on these files.

The [main README](../README.md) shows how to install ITGM and has the roadmap.

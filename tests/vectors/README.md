# Test Vectors

JSON files in this folder hold expected results (for example, graphs and their
codewords) shared by the Python tests (`tests/`) and the C++ tests
(`cpp/tests/`), so both backends are checked against the same data.

| File | Contents |
| --- | --- |
| `codes/thesis_examples.json` | The worked examples of Chapter 6 of the thesis and their codewords. |
| `codes/integers.json` | Elias gamma, delta and omega, the quasi-uniform code, and the fixed-length code. |
| `codes/subsets.json` | Binomials, their logarithms, and subset ranks with their codewords. |
| `codes/random_graphs.json` | Seeded random graphs of every type with their codewords and lengths, lengths computed from counts alone, and the offsets of type views. |
| `compression/examples.json` | The worked examples of Chapter 7 of the thesis compressed in every mode: compressed graphs, codewords and MDL scores. |
| `compression/random_graphs.json` | The same for seeded random graphs of every type. |
| `compression/instances.json` | Every instance of a pattern in seeded random graphs. |
| `compression/selection.json` | The instances each selection method chooses, and how many steps the exact search takes. |
| `compression/collections.json` | Collections of graphs: the instances and graphs chosen in every mode, with their scores and codewords. |
| `mining/searches.json` | Searches of seeded random graphs: every pattern in the order it was found, its scores and its instances. |
| `mining/collections.json` | The same for collections of graphs. |
| `mining/symmetries.json` | Generators of the automorphisms of symmetric and random graphs. |
| `mining/folders.json` | Command lines of `itgm mine` and `itgm results`, their output, and every byte of the results folders they write. |
| `itgad/anomalies.json` | The anomalies that `itgad` finds in seeded random graphs with altered copies of a norm: their places, changes, codewords and scores. |
| `itgad/cli.json` | Command lines of `itgad`, with the files and results folders that they read, their exit status and output. |
| `io/cases.json` | Files in each format, the dataset each holds, what each writer writes for it, and the errors bad input raises; and `.instances` files. |
| `cli/cases.json` | Command lines of the `itgm` tool, with their exit status and output. |

The files are written by Python: `codes/thesis_examples.json` by
`python -m tests.vectors.codes.make_thesis_examples`, and the rest by
`python -m tests.vectors.make_vectors` (those of `compression/`,
`mining/` and `itgad/` are built in `compression_vectors.py`, `mining_vectors.py` and
`itgad_vectors.py`). `test_vectors.py` checks that the files
are up to date, so a change to what the Python code computes fails the tests until
the files are regenerated. The inputs read by `io/cases.json` are in `io/inputs/`
and in `docs/examples/`.

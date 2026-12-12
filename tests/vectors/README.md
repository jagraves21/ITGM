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
| `io/cases.json` | Files in each format, the dataset each holds, what each writer writes for it, and the errors bad input raises. |
| `cli/cases.json` | Command lines of the `itgm` tool, with their exit status and output. |

The files are written by Python: `codes/thesis_examples.json` by
`python -m tests.vectors.codes.make_thesis_examples`, and the rest by
`python -m tests.vectors.make_vectors`. `test_vectors.py` checks that the files
are up to date, so a change to what the Python code computes fails the tests until
the files are regenerated. The inputs read by `io/cases.json` are in `io/inputs/`
and in `docs/examples/`.

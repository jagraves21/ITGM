# Using ITGM in C++

The C++ library is a port of the Python library's graphs, codes and file
formats: the same graphs give the same codewords and lengths, and the same files
read and write the same way. Its tools, `itgm` and `itgm-<command>`, take the same
options and print the same output as the Python ones
([Command-Line Tools](command-line.md)), except that they do not read or write
GraphML and GML. This page shows how to build the library and use it from C++; it
follows [Using ITGM in Python](python.md), which explains the ideas.

## Building and Installing

The library needs a C++17 compiler (GCC 8+, Clang 7+ or Visual Studio 2019+; on
macOS, 10.15 or later) and
CMake 3.20 or later, and nothing else. From the repository's root folder:

```bash
cmake -S cpp -B build
cmake --build build
ctest --test-dir build --output-on-failure  # optional
cmake --install build --prefix ~/.local     # the library, headers and tools
```

This builds the library `itgm`, the tools `itgm` and `itgm-convert`, `-info`,
`-encode`, `-length` and `-decode`, the tests, and the benchmark runner
`itgm-bench-codes` (see [benchmarks/README.md](../../benchmarks/README.md)).

| CMake Option | Default | Builds |
| --- | --- | --- |
| `ITGM_BUILD_TOOLS` | `ON` | the command-line tools |
| `ITGM_BUILD_TESTS` | `ON` at the top level | the tests (they download doctest and nlohmann/json if they are not installed) |
| `ITGM_BUILD_BENCHMARKS` | `ON` at the top level | the benchmark runner |
| `ITGM_WARNINGS_AS_ERRORS` | `OFF` | with compiler warnings as errors |

## Using the Library from CMake

After `cmake --install`, another CMake project finds the library with
`find_package` (add the install prefix to `CMAKE_PREFIX_PATH` if it is not a
standard one):

```cmake
find_package(itgm REQUIRED)
target_link_libraries(my_program PRIVATE itgm::itgm)
```

Without installing, `add_subdirectory(path/to/ITGM/cpp)` gives the same
`itgm::itgm` target, without the tests and benchmarks.

## Headers and Names

Everything is in the namespace `itgm`; the codes are in `itgm::codes` and the
file formats in `itgm::io`. The headers mirror the Python modules:

| Header | Python | Contents |
| --- | --- | --- |
| `itgm/graphs/graph.hpp` | `itgm.graphs` | `Graph` |
| `itgm/graphs/edges.hpp` | `itgm.graphs` | `Edge` (made by `Edge::undirected` and `Edge::directed`) |
| `itgm/graphs/labels.hpp` | `itgm.graphs` | `Part`, `Alphabets`, `LabelMap`, `LabelMaps` |
| `itgm/graphs/graph_type.hpp` | `itgm.graphs` | `GraphType`, `Directedness`, `Labeling` |
| `itgm/graphs/builder.hpp` | `itgm.graphs` | `GraphBuilder` |
| `itgm/graphs/dataset.hpp` | `itgm.graphs` | `Dataset` |
| `itgm/codes/graph_code.hpp` | `itgm.codes` | `GraphCode`, `GraphStats`, `encode`, `decode`, `length`, `theoretical_length`, `view_offset` |
| `itgm/codes/config.hpp` | `itgm.codes` | `CodeConfig` |
| `itgm/codes/canonical.hpp` | `itgm.codes.canonical` | `canonical_graph`, `canonical_order`, `is_isomorphic` |
| `itgm/codes/integers.hpp`, `subsets.hpp`, `matrix.hpp`, `bits.hpp` | the same modules | the integer, subset and matrix codes, `Bits`, `BitWriter`, `BitReader` |
| `itgm/io/native.hpp` | `itgm.io` | `read_graph`, `read_dataset`, `write_graph`, `write_dataset` |
| `itgm/io/label_maps.hpp` | `itgm.io` | `read_label_maps`, `write_label_maps` |
| `itgm/io/formats.hpp` | `itgm.io` | SUBDUE, gSpan, edge lists and TU Dortmund datasets |
| `itgm/errors.hpp` | `itgm.errors` | `GraphError`, `GraphTypeError`, `FormatError`, `CodeError`, `DecodeError`, and `FileError` for files that cannot be opened |
| `itgm/bigint.hpp` | Python's `int` | `BigUint`, the unsigned big integer behind subset ranks |
| `itgm/interrupt.hpp` | | `set_interrupt_check`, a hook that long computations call now and then |

The differences from Python come from the language:

- Code settings are enums: `IntegerCode::delta`, `gamma`, `omega`;
  `CountCode::k_minus_n_plus_1`, `k`, `k_plus_1`; and `CanonicalForm::refined`,
  `lexmin`. The Python `theoretical=True` is a separate function,
  `theoretical_length`.
- Vertex and label sets are sorted `std::vector<int>`s, and `GraphType`'s flags
  are fields (`t.multi = true`).
- Error messages are the Python ones, word for word.
- Long computations (the canonical form and the ranks of large subsets) call
  the function given to `set_interrupt_check` every so often; it may throw to
  stop them. The Python bindings use it for Ctrl-C. Nothing is installed by
  default.

## Graphs and Codewords

The examples are in `docs/guide/cpp/`, and the C++ tests build and run each one
from the repository's root folder, checking that it prints what is shown here.
The first builds the molecule of [Using ITGM in Python](python.md#graphs):

[`build_graph.cpp`](cpp/build_graph.cpp):

```cpp
// Builds a small labeled graph and prints its minimal type and codeword.
#include <iostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/graphs/builder.hpp"

int main() {
	itgm::GraphBuilder b;
	const int c = b.add_vertex({0});
	const int h1 = b.add_vertex({1});
	const int h2 = b.add_vertex({1});
	b.add_edge({c, h1});
	b.add_edge({c, h2});
	const itgm::Graph mol = b.build();
	std::cout << mol.num_vertices() << " vertices, " << mol.num_edges() << " edges\n";

	itgm::GraphType t;
	t.vertex_labeling = itgm::Labeling::single;
	std::cout << std::boolalpha << (mol.minimal_type() == t) << "\n";
	std::cout << itgm::codes::encode(mol).str() << "\n";
}
```

prints

```text
3 vertices, 2 edges
true
0101010101010010011
```

Encoding the example graph [`graph`](../theory/graph-types.md#graph-a-simple-graph)
gives the codeword in [How graphs are encoded](../theory/encoding.md):

[`encode.cpp`](cpp/encode.cpp):

```cpp
// Reads the example graph "graph", encodes it, and prints the codeword, its
// parts and its lengths.
#include <iomanip>
#include <iostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/io/native.hpp"

int main() {
	const itgm::Graph g = itgm::io::read_graph("docs/examples/graph/graph.itgm");
	const itgm::codes::GraphCode code(g.minimal_type(), g.alphabets());
	const itgm::codes::Bits bits = code.encode(g);
	std::cout << bits.str() << " (" << bits.size() << " bits)\n";
	for (const auto& [name, part] : code.parts(g)) {
		std::cout << name << " " << part.str() << "\n";
	}
	std::cout << code.length(g) << " " << std::fixed << std::setprecision(3)
	          << code.theoretical_length(g) << "\n";
}
```

prints

```text
0111001110011100100001000010110110111101 (40 bits)
vertex count 01110
undirected edge count 01110
I+ 011100100001000010110110111101
40 39.841
```

## Choosing the Code

`CodeConfig` picks the integer code, the count code and the canonical form, and
`as_type` views a graph as a more general type, as in
[Python](python.md#choosing-the-code):

[`settings.cpp`](cpp/settings.cpp):

```cpp
// Encodes the example graph "graph" with Elias gamma, and as a more general type.
#include <iostream>

#include "itgm/codes/graph_code.hpp"
#include "itgm/io/native.hpp"

int main() {
	using namespace itgm;
	using namespace itgm::codes;
	const Graph g = io::read_graph("docs/examples/graph/graph.itgm");

	CodeConfig config;
	config.integer_code = IntegerCode::gamma;
	std::cout << GraphCode(g.minimal_type(), g.alphabets(), config).encode(g).str()
	          << "\n";

	GraphType t;
	t.directedness = Directedness::mixed;
	t.vertex_labeling = Labeling::multi;
	const Graph gt = g.as_type(t);
	std::cout << GraphCode(t, gt.alphabets()).length(gt) << " "
	          << view_offset(g.minimal_type(), t) << "\n";
}
```

prints

```text
0011000110001100100001000010110110111101
42 2
```

## Decoding a Codeword

`decode` returns the graph in canonical order. A bad codeword throws
`DecodeError`, a `CodeError`; every error the library throws is an
`itgm::Error`, a `std::runtime_error`:

[`decode.cpp`](cpp/decode.cpp):

```cpp
// Decodes a codeword of the simple-graph code, and handles a bad codeword.
#include <iostream>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/native.hpp"

int main() {
	using namespace itgm;
	const Graph g = io::read_graph("docs/examples/graph/graph.itgm");
	const codes::GraphCode code(g.minimal_type(), g.alphabets());

	const Graph decoded = code.decode("0111001110011100100001000010110110111101");
	std::cout << decoded.repr() << "\n";
	std::cout << std::boolalpha << codes::is_isomorphic(decoded, g) << "\n";

	try {
		code.decode("01110011100");
	} catch (const DecodeError& e) {
		std::cout << "DecodeError: " << e.what() << "\n";
	}
}
```

prints

```text
Graph(num_vertices=6, edges=[UndirectedEdge({0, 1}), UndirectedEdge({2, 5}), UndirectedEdge({3, 4}), UndirectedEdge({3, 5}), UndirectedEdge({4, 5})])
true
DecodeError: codeword ends inside a run of zeros
```

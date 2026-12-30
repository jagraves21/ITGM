# Using ITGM in C++

The C++ library is a port of the Python library's graphs, codes, file formats,
compression and search for patterns: the same graphs give the same codewords, lengths,
instances and patterns, and the same files read and write the same way. Its
tools, `itgm` and `itgm-<command>`, take the same options and print the same output as
the Python ones ([Command-Line Tools](command-line.md)), except that they do not read or
write GraphML and GML. This page shows how to build the library and use it from C++; it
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
`-encode`, `-length`, `-decode`, `-score`, `-compress`, `-decompress` and
`-instances`, `-mine` and `-results`, the library and tool `itgad`, the tests, and the benchmark runners `itgm-bench-codes` and
`itgm-bench-compression` (see [benchmarks/README.md](../../benchmarks/README.md)).

| CMake Option | Default | Builds |
| --- | --- | --- |
| `ITGM_BUILD_TOOLS` | `ON` | the command-line tools |
| `ITGM_BUILD_TESTS` | `ON` at the top level | the tests (they download doctest and nlohmann/json if they are not installed) |
| `ITGM_BUILD_BENCHMARKS` | `ON` at the top level | the benchmark runners |
| `ITGM_WARNINGS_AS_ERRORS` | `ON` at the top level | with compiler warnings as errors; turn it off if a compiler we have not tried stops on a warning |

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

Both also give `itgm::itgad`, the separate library for [anomalies](#finding-anomalies), in the
namespace `itgad`.

## Headers and Names

Everything is in the namespace `itgm`; the codes are in `itgm::codes`,
compression is in `itgm::compression`, the search for patterns in `itgm::mining` and the
file formats in `itgm::io`. The headers mirror the Python modules:

| Header | Python | Contents |
| --- | --- | --- |
| `itgm/graphs/graph.hpp` | `itgm.graphs` | `Graph` |
| `itgm/graphs/edges.hpp` | `itgm.graphs` | `Edge` (made by `Edge::undirected` and `Edge::directed`) |
| `itgm/graphs/labels.hpp` | `itgm.graphs` | `Part`, `Alphabets`, `LabelMap`, `LabelMaps` |
| `itgm/graphs/graph_type.hpp` | `itgm.graphs` | `GraphType`, `Directedness`, `Labeling` |
| `itgm/graphs/builder.hpp` | `itgm.graphs` | `GraphBuilder` |
| `itgm/graphs/dataset.hpp` | `itgm.graphs` | `Dataset`, `match_labels` |
| `itgm/codes/graph_code.hpp` | `itgm.codes` | `GraphCode`, `GraphStats`, `encode`, `decode`, `length`, `theoretical_length`, `view_offset` |
| `itgm/codes/config.hpp` | `itgm.codes` | `CodeConfig` |
| `itgm/codes/canonical.hpp` | `itgm.codes.canonical` | `canonical_graph`, `canonical_order`, `is_isomorphic` |
| `itgm/codes/integers.hpp`, `subsets.hpp`, `matrix.hpp`, `bits.hpp` | the same modules | the integer, subset and matrix codes, `Bits`, `BitWriter`, `BitReader` |
| `itgm/compression/instances.hpp`, `find.hpp`, `select.hpp` | `itgm.compression` | `Instance`, `find_instances`, `complete_instance`, `select_instances` |
| `itgm/compression/compress.hpp`, `decompress.hpp`, `codeword.hpp` | `itgm.compression` | `compress`, `decompress`, `encode_compressed`, `decode_compressed` |
| `itgm/compression/collection.hpp` | `itgm.compression` | `find_in_collection`, `select_in_collection`, `collection_score`, `encode_collection`, `decode_collection`, for collections of graphs |
| `itgm/compression/length.hpp` | `itgm.compression` | `compressed_length`, `mdl_score`, `Score` |
| `itgm/compression/scheme.hpp`, `attachments.hpp`, `ports.hpp`, `header.hpp`, `names.hpp` | the same modules | `Mode`, what the compressed graph and its codeword are made of, `compressed_label_maps` |
| `itgm/mining/miner.hpp` | `itgm.mining` | `mine`, `resume`, `Miner` |
| `itgm/mining/settings.hpp`, `hooks.hpp`, `result.hpp` | `itgm.mining` | `Settings`; `Hooks`, `Candidate`, `Status`, `Verdict`; `MiningResult`, `MinedPattern`, `ExtensionGraph` |
| `itgm/mining/saved.hpp` | `itgm.mining` | `Run`, `save_result`, `combine_run`, `check_run`, for results folders |
| `itgm/mining/extend.hpp`, `bound.hpp`, `initial.hpp`, `joined.hpp`, `places.hpp`, `duplicates.hpp`, `scoring.hpp`, `store.hpp`, `disk.hpp`, `spilling.hpp`, `state.hpp`, `binary.hpp` | the same modules | the parts of the search and of its results folders |
| `itgm/io/native.hpp` | `itgm.io` | `read_graph`, `read_dataset`, `write_graph`, `write_dataset` |
| `itgm/io/label_maps.hpp` | `itgm.io` | `read_label_maps`, `write_label_maps` |
| `itgm/io/instances.hpp` | `itgm.io` | `read_instances`, `write_instances`, and the same for collections |
| `itgm/io/formats.hpp` | `itgm.io` | SUBDUE, gSpan, edge lists and TU Dortmund datasets |
| `itgm/errors.hpp` | `itgm.errors` | `GraphError`, `GraphTypeError`, `FormatError`, `CodeError`, `DecodeError`, `CompressionError`, `MiningError`, `DiskError`, and `FileError` for files that cannot be opened |
| `itgm/bigint.hpp` | Python's `int` | `BigUint`, the unsigned big integer behind subset ranks |
| `itgm/interrupt.hpp` | | `set_interrupt_check`, a hook that long computations call now and then |
| `itgad/anomalies.hpp`, `changes.hpp` | `itgad` | `find_anomalies`, `Options`, `Findings`, `Anomaly`; `Change`, `ChangeKind`, `Costs` |
| `itgad/change_code.hpp`, `extra_code.hpp`, `near.hpp`, `extra.hpp`, `errors.hpp` | `itgad.code`, and the same modules | the codes behind the score in bits, and the parts of the search |

The differences from Python come from the language:

- Code settings are enums: `IntegerCode::delta`, `gamma`, `omega`;
  `CountCode::k_minus_n_plus_1`, `k`, `k_plus_1`; and `CanonicalForm::refined`,
  `lexmin`. The Python `theoretical=True` is a separate function:
  `theoretical_length`, `theoretical_compressed_length`, `theoretical_mdl_score`,
  `theoretical_collection_score`.
- The keyword arguments of the compression functions are the fields of a struct:
  `CompressOptions` (`mode`, `graph_type`, `check`), `LengthOptions` (those and
  `config`) and `SelectOptions` (those and `theoretical`, `method`, `objective`,
  `limit`). The method `"auto"` is `Method::auto_`.
- The keyword arguments of `mine` are the fields of `Settings`, and the functions are
  those of `Hooks`, which see label numbers, not names. The results folder is the
  last argument of `mine` and the first of `resume`. What Python gives as a warning is
  in `MiningResult::warnings`. The ways to search are
  `SearchBy::breadth_first`, `beam`, `depth_first`, `best_first`, `random` and
  `branch_and_bound`, and `exhaustive()` is a function of `MiningResult`.
- For a collection, `by_graph(instances)` of `MiningResult` and `Candidate` sorts
  instances by graph, where Python has `instances_by_graph`.
- `Score`, `Selection` and `MinedPattern` hold lengths as `double`s, which are whole numbers unless
  the lengths are theoretical.
- Vertex and label sets are sorted `std::vector<int>`s, and `GraphType`'s flags
  are fields (`t.multi = true`).
- Error messages are the Python ones, word for word.
- Long computations (such as the canonical form and the exact instance search) call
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

## Compressing a Graph

The example is that of [Using ITGM in Python](python.md#compressing-a-graph): it
finds the pattern's instances, chooses the disjoint ones that make $L(D \mid H)$
shortest, scores the pattern in every mode, and rebuilds the data graph from its
codeword. The functions check their arguments and throw a `CompressionError` for
instances that overlap or do not match:

[`compress.cpp`](cpp/compress.cpp):

```cpp
// Finds a pattern's instances, chooses the ones to compress by, prints the MDL
// score, and sends the data graph as a codeword and back.
#include <iostream>
#include <string>
#include <vector>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/codeword.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/io/native.hpp"

int main() {
	using namespace itgm;
	using namespace itgm::compression;
	const std::string folder = "docs/examples/compression-";
	const Graph data = io::read_graph(folder + "data/compression-data.itgm");
	const Graph pattern = io::read_graph(folder + "pattern/compression-pattern.itgm");

	const std::vector<Instance> found = find_instances(data, pattern);
	const Selection chosen = select_instances(data, pattern, found);
	std::cout << found.size() << " instances, " << chosen.instances.size()
	          << " chosen\n";

	for (Mode mode : modes) {
		LengthOptions options;
		options.mode = mode;
		const Score score = mdl_score(data, pattern, chosen.instances, options);
		std::cout << mode_name(mode) << " " << score.pattern << " + " << score.data
		          << " bits, not " << score.uncompressed << "\n";
	}

	const Compressed c = compress(data, pattern, chosen.instances);
	std::cout << c.graph.num_vertices() << " vertices, " << c.graph.num_edges()
	          << " edges\n";
	const codes::Bits bits = encode_compressed(c);
	const Graph decoded =
	    decode_compressed(bits, pattern, data.minimal_type(), data.alphabets());
	std::cout << bits.size() << " bits, " << std::boolalpha
	          << codes::is_isomorphic(decoded, data) << "\n";
}
```

prints

```text
3 instances, 2 chosen
collapsing 51 + 57 bits, not 201
non-collapsing 51 + 72 bits, not 201
lossless 51 + 83 bits, not 201
lossless-ports 51 + 114 bits, not 201
5 vertices, 6 edges
83 bits, true
```

`SelectOptions` asks for another search. With `method = Method::exact` the search
goes on until it has a best set or has taken `limit` steps (20,000,000 by default),
and `objective = Objective::size` asks for the most instances.

## Finding Patterns

`mine` finds the patterns with the smallest $L(H) + L(D \mid H)$; [Finding
Patterns](mining.md) explains what its settings mean. The example searches the toy graph
of that page. It then asks for the pattern with the largest importance, which here is its
size times how many disjoint instances were chosen, among those with at most three
vertices:

[`mine.cpp`](cpp/mine.cpp):

```cpp
// Finds the patterns that compress a graph best, then those that a function likes best.
#include <iostream>

#include "itgm/io/native.hpp"
#include "itgm/mining/miner.hpp"

int main() {
	using namespace itgm;
	using namespace itgm::mining;
	const Graph data =
	    io::read_graph("docs/examples/toy-labeled-graph/toy-labeled-graph.itgm");

	Settings settings;
	settings.top_k = 3;
	settings.max_size = 3;
	const MiningResult result = mine(data, settings);
	for (const MinedPattern& p : result.patterns) {
		std::cout << "pattern " << p.id << ": " << p.graph->num_edges() << " edges, "
		          << p.num_instances << " instances, " << p.instances.size()
		          << " chosen, saves " << p.bits_saved() << " bits\n";
	}
	std::cout << result.stopped << "\n";

	Hooks hooks;
	hooks.importance = [](const Candidate& c) {
		return c.size() * static_cast<double>(c.instances().size());
	};
	hooks.filter = [](const Candidate& c) {
		return c.graph()->num_vertices() <= 3 ? Verdict::keep : Verdict::prune;
	};
	hooks.watch = [](const Status& s) {
		if (s.event == Event::size) {
			std::cout << "size " << s.size << ": " << s.found << " patterns\n";
		}
	};
	const MinedPattern best = mine(data, settings, hooks).patterns.at(0);
	std::cout << "pattern " << best.id << ": importance " << *best.importance << "\n";
}
```

prints

```text
pattern 48: 3 edges, 10 instances, 4 chosen, saves 99 bits
pattern 71: 3 edges, 3 instances, 3 chosen, saves 92 bits
pattern 24: 2 edges, 4 instances, 4 chosen, saves 73 bits
it reached max_size 3
size 0: 8 patterns
size 1: 8 patterns
size 2: 15 patterns
size 3: 1 patterns
pattern 24: importance 8
```

`Miner` searches one size at a time, for programs that want to decide after each size
whether to go on: call `step()` while `finished()` is false, and `result()` at any time.
`count_next()` says how many instances the next size can have.

Given a folder, `mine` and `Miner` save the search there while it runs, and `resume` goes
on with one that was stopped. `Run` reads the folder. The files are the ones that Python
writes (see [Saved Results](mining.md#saved-results)), so each language can read
and resume what the other saved.

[`results.cpp`](cpp/results.cpp):

```cpp
// Saves a search in a results folder, goes on with it, and reads the folder.
#include <filesystem>
#include <iostream>

#include "itgm/io/native.hpp"
#include "itgm/mining/miner.hpp"
#include "itgm/mining/saved.hpp"

void print(const std::filesystem::path& folder) {
	itgm::mining::Run run(folder);
	std::cout << run.size() << " saved patterns\n";
	for (const itgm::mining::MinedPattern& p : run.top()) {
		std::cout << "pattern " << p.id << " saves " << p.bits_saved()
		          << " bits, extends " << run.parents(p.id).size()
		          << " patterns and has " << run.chosen(p.id).size()
		          << " chosen instances\n";
	}
}

int main() {
	using namespace itgm;
	using namespace itgm::mining;
	const Dataset data =
	    io::read_dataset("docs/examples/toy-labeled-graph/toy-labeled-graph.itgm",
		                 "docs/examples/toy-labeled-graph/toy-labeled-graph.labels");
	const auto folder = std::filesystem::temp_directory_path() / "itgm-example";
	std::filesystem::remove_all(folder);

	Settings settings;
	settings.top_k = 3;
	settings.extension_graph = true;
	{
		Miner miner(data, settings, {}, folder);
		miner.step(); // the single vertices
		miner.step(); // the single edges
	} // The program could end here.

	const MiningResult result = resume(folder, 3); // up to 3 edges
	std::cout << result.stopped << "\n";

	print(folder);
	std::filesystem::remove_all(folder);
}
```

prints

```text
it reached max_size 3
72 saved patterns
pattern 48 saves 99 bits, extends 3 patterns and has 4 chosen instances
pattern 71 saves 92 bits, extends 3 patterns and has 3 chosen instances
pattern 24 saves 73 bits, extends 2 patterns and has 4 chosen instances
```

## Finding Anomalies

`itgad::find_anomalies` takes the data and a norm, such as the best pattern of `mine`, and
gives what [Finding Anomalies](anomalies.md) describes. The keyword arguments of Python are
the fields of `itgad::Options`, with `changed`, `missing` and `extra` for the kinds. The program
must link with `itgm::itgad`.

[`anomalies.cpp`](cpp/anomalies.cpp):

```cpp
// Finds the best pattern of a graph, then the places that almost follow it.
#include "itgad/anomalies.hpp"

#include <iostream>

#include "itgm/io/native.hpp"
#include "itgm/mining/miner.hpp"

namespace {

void print(const itgad::Anomaly& a) {
	std::cout << a.kind() << ", score " << a.score << ":";
	for (const itgad::Change& c : a.changes) {
		std::cout << " " << itgad::change_kind_name(c.kind) << " " << c.where;
	}
	std::cout << "\n";
}

} // namespace

int main() {
	const itgm::Graph data = itgm::io::read_graph("docs/examples/orders/orders.itgm");
	const itgm::mining::MinedPattern best = itgm::mining::mine(data).patterns.at(0);

	itgad::Options options;
	options.costs.missing_vertex = 0.25;
	options.costs.missing_edge = 0.25;
	const itgad::Findings found = itgad::find_anomalies(data, *best.graph, options);
	std::cout << found.num_instances << " places have the norm\n";
	for (const itgad::Anomaly& a : found.anomalies) {
		print(a);
	}
	for (const itgad::Anomaly& a : found.extras) {
		print(a);
	}
}
```

prints

```text
5 places have the norm
missing, score 0.5: missing-vertex 2 missing-edge 1
changed, score 1: vertex-label 2
extra, score 0.333333: extra-vertex 21 extra-edge 16
extra, score 0.666667: extra-vertex 8 extra-edge 6
extra, score 0.666667: extra-vertex 29 extra-edge 22
```

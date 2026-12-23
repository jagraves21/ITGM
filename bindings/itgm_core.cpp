// Python bindings for the itgm C++ library (module itgm._core).
//
// This layer stays thin: it converts plain Python values (ints, strings, lists
// and tuples) to the library's types and back, and calls functions from
// cpp/include/itgm. The Python objects (Graph, GraphType, CodeConfig, Bits, ...)
// are translated by itgm/_cpp, which gives these functions the same
// signatures as the pure-Python backend in itgm/_pure.
//
// Graph data, in both directions, is
//     (num_vertices, edges, vertex_labels, (vertex, undirected, directed))
// where each edge is (tail, head, labels) with tail None for an undirected edge
// (head is then its vertex set), and every set is a sorted list.
//
// Long computations release the GIL, and C++ exceptions become the matching
// itgm.errors classes with the same messages. Ctrl-C stops a long computation:
// the library polls an interrupt check, which raises KeyboardInterrupt.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <optional>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "itgm/bigint.hpp"
#include "itgm/codes/bits.hpp"
#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/compression/length.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/errors.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/interrupt.hpp"
#include "itgm/version.hpp"

namespace py = pybind11;

namespace {

using itgm::Alphabets;
using itgm::Edge;
using itgm::Graph;
using itgm::GraphType;
using itgm::codes::CodeConfig;
using itgm::compression::Instance;

using IntList = std::vector<int>;
using EdgeData = std::tuple<std::optional<IntList>, IntList, IntList>;
using AlphabetData = std::tuple<int, int, int>;
using GraphData =
    std::tuple<int, std::vector<EdgeData>, std::vector<IntList>, AlphabetData>;
// (directedness, hyper, multi, loops, vertex, undirected and directed labeling)
using TypeData = std::tuple<std::string, bool, bool, bool, int, int, int>;
// (count code, canonical form, integer code), by name
using ConfigData = std::tuple<std::string, std::string, std::string>;
// (vertices, edges)
using InstanceData = std::pair<IntList, IntList>;

Graph make_graph(int num_vertices, const std::vector<EdgeData>& edges,
                 const std::vector<IntList>& vertex_labels,
                 const AlphabetData& alphabets) {
	std::vector<Edge> es;
	es.reserve(edges.size());
	for (const auto& [tail, head, labels] : edges) {
		es.push_back(tail ? Edge::directed(*tail, head, labels)
		                  : Edge::undirected(head, labels));
	}
	std::vector<itgm::IntSet> vl(vertex_labels.begin(), vertex_labels.end());
	const auto& [a, b, c] = alphabets;
	return Graph(num_vertices, std::move(es), std::move(vl), Alphabets(a, b, c));
}

IntList to_list(const itgm::IntSet& s) {
	return IntList(s.begin(), s.end());
}

GraphData graph_data(const Graph& g) {
	std::vector<EdgeData> edges;
	edges.reserve(g.edges().size());
	for (const Edge& e : g.edges()) {
		if (e.is_directed()) {
			edges.emplace_back(to_list(e.tail()), to_list(e.head()),
			                   to_list(e.labels()));
		} else {
			edges.emplace_back(std::nullopt, to_list(e.vertices()),
			                   to_list(e.labels()));
		}
	}
	std::vector<IntList> vl;
	vl.reserve(g.vertex_labels().size());
	for (const auto& s : g.vertex_labels()) {
		vl.push_back(to_list(s));
	}
	const Alphabets& a = g.alphabets();
	return {g.num_vertices(),
	        std::move(edges),
	        std::move(vl),
	        {a.vertex(), a.undirected(), a.directed()}};
}

itgm::Labeling labeling(int value) {
	if (value < 0 || value > 2) {
		throw itgm::GraphError("labeling must be 0, 1 or 2, got " +
		                       std::to_string(value));
	}
	return static_cast<itgm::Labeling>(value);
}

GraphType make_type(const TypeData& data) {
	const auto& [directedness, hyper, multi, loops, vl, ul, dl] = data;
	GraphType t;
	if (directedness == "undirected") {
		t.directedness = itgm::Directedness::undirected;
	} else if (directedness == "directed") {
		t.directedness = itgm::Directedness::directed;
	} else if (directedness == "mixed") {
		t.directedness = itgm::Directedness::mixed;
	} else {
		throw itgm::GraphError("unknown directedness " + directedness);
	}
	t.hyper = hyper;
	t.multi = multi;
	t.loops = loops;
	t.vertex_labeling = labeling(vl);
	t.undirected_labeling = labeling(ul);
	t.directed_labeling = labeling(dl);
	return t;
}

CodeConfig make_config(const ConfigData& config) {
	const auto& [count, form, integer] = config;
	CodeConfig c;
	c.count_code = itgm::codes::count_code_from_name(count);
	c.canonical_form = itgm::codes::canonical_form_from_name(form);
	c.integer_code = itgm::codes::integer_code_from_name(integer);
	return c;
}

itgm::codes::GraphCode make_code(const TypeData& type, const AlphabetData& alphabets,
                                 const ConfigData& config) {
	const auto& [a, b, d] = alphabets;
	return itgm::codes::GraphCode(make_type(type), Alphabets(a, b, d),
	                              make_config(config));
}

std::vector<Instance> make_instances(std::vector<InstanceData>& data) {
	std::vector<Instance> out;
	out.reserve(data.size());
	for (auto& [vertices, edges] : data) {
		out.emplace_back(std::move(vertices), std::move(edges));
	}
	return out;
}

py::tuple int_tuple(const IntList& items) {
	py::tuple out(items.size());
	for (std::size_t i = 0; i < items.size(); ++i) {
		out[i] = items[i];
	}
	return out;
}

// Instances as a list of (vertices, edges) pairs of tuples.
py::list instance_data(const std::vector<Instance>& instances) {
	py::list out(instances.size());
	for (std::size_t i = 0; i < instances.size(); ++i) {
		out[i] = py::make_tuple(int_tuple(instances[i].vertices),
		                        int_tuple(instances[i].edges));
	}
	return out;
}

// The settings that compressed_length and select_instances share.
template <typename Options>
Options make_options(const std::string& mode, const std::optional<TypeData>& type,
                     const ConfigData& config, bool check) {
	Options o;
	o.mode = itgm::compression::mode_from_name(mode);
	if (type) {
		o.graph_type = make_type(*type);
	}
	o.config = make_config(config);
	o.check = check;
	return o;
}

// A length as an int, or as a float if it is theoretical.
py::object length_object(double length, bool theoretical) {
	if (theoretical) {
		return py::float_(length);
	}
	return py::int_(static_cast<std::uint64_t>(length));
}

// The interrupt check installed while Python runs: raises KeyboardInterrupt (or
// whatever a signal handler raised) inside the C++ computation.
void check_signals() {
	py::gil_scoped_acquire gil;
	if (PyErr_CheckSignals() != 0) {
		throw py::error_already_set();
	}
}

} // namespace

PYBIND11_MODULE(_core, m) {
	m.doc() = "C++ backend for itgm";

	// C++ exceptions become the Python classes in itgm.errors, most derived first.
	// The classes are kept for the life of the process.
	static PyObject* graph_error = nullptr;
	static PyObject* graph_type_error = nullptr;
	static PyObject* format_error = nullptr;
	static PyObject* code_error = nullptr;
	static PyObject* decode_error = nullptr;
	static PyObject* compression_error = nullptr;
	{
		py::module_ errors = py::module_::import("itgm.errors");
		graph_error = py::object(errors.attr("GraphError")).release().ptr();
		graph_type_error = py::object(errors.attr("GraphTypeError")).release().ptr();
		format_error = py::object(errors.attr("FormatError")).release().ptr();
		code_error = py::object(errors.attr("CodeError")).release().ptr();
		decode_error = py::object(errors.attr("DecodeError")).release().ptr();
		compression_error = py::object(errors.attr("CompressionError")).release().ptr();
	}
	py::register_exception_translator([](std::exception_ptr p) {
		try {
			if (p) {
				std::rethrow_exception(p);
			}
		} catch (const itgm::GraphTypeError& e) {
			PyErr_SetString(graph_type_error, e.what());
		} catch (const itgm::FormatError& e) {
			PyErr_SetString(format_error, e.what());
		} catch (const itgm::GraphError& e) {
			PyErr_SetString(graph_error, e.what());
		} catch (const itgm::DecodeError& e) {
			PyErr_SetString(decode_error, e.what());
		} catch (const itgm::CodeError& e) {
			PyErr_SetString(code_error, e.what());
		} catch (const itgm::CompressionError& e) {
			PyErr_SetString(compression_error, e.what());
		} catch (const itgm::Error& e) {
			PyErr_SetString(PyExc_ValueError, e.what());
		}
	});

	itgm::set_interrupt_check(&check_signals);

	m.def("version", &itgm::version, "Return the version of the C++ library.");

	py::class_<Graph>(m, "Graph",
	                  "A C++ graph, built from graph data (see the module source).")
	    .def(py::init(&make_graph), py::arg("num_vertices"), py::arg("edges"),
		     py::arg("vertex_labels"), py::arg("alphabets"))
	    .def("data", &graph_data,
		     "The graph data: vertices, edges, labels, alphabets.");

	m.def(
	    "canonical_order",
	    [](const Graph& g, const std::string& form) {
		    const auto f = itgm::codes::canonical_form_from_name(form);
		    py::gil_scoped_release release;
		    return itgm::codes::canonical_order(g, f);
	    },
	    py::arg("graph"), py::arg("form"));

	m.def(
	    "is_isomorphic",
	    [](const Graph& g, const Graph& h) {
		    py::gil_scoped_release release;
		    return itgm::codes::is_isomorphic(g, h);
	    },
	    py::arg("g"), py::arg("h"));

	m.def(
	    "code_parts",
	    [](const Graph& g, const TypeData& type, const AlphabetData& alphabets,
		   const ConfigData& config) {
		    const auto code = make_code(type, alphabets, config);
		    std::vector<std::pair<std::string, std::string>> out;
		    {
			    py::gil_scoped_release release;
			    for (auto& [name, bits] : code.parts(g)) {
				    out.emplace_back(std::move(name), bits.str());
			    }
		    }
		    return out;
	    },
	    py::arg("graph"), py::arg("graph_type"), py::arg("alphabets"),
	    py::arg("config"),
	    "The named pieces of g's codeword, as strings of 0s and 1s.");

	m.def(
	    "code_decode_from",
	    [](const std::string& bits, std::size_t position, const TypeData& type,
		   const AlphabetData& alphabets, const ConfigData& config) {
		    const auto code = make_code(type, alphabets, config);
		    std::optional<Graph> g;
		    std::size_t end = 0;
		    {
			    py::gil_scoped_release release;
			    itgm::codes::BitReader reader(bits.substr(position));
			    g.emplace(code.decode_from(reader));
			    end = position + reader.position();
		    }
		    return std::make_pair(graph_data(*g), end);
	    },
	    py::arg("bits"), py::arg("position"), py::arg("graph_type"),
	    py::arg("alphabets"), py::arg("config"),
	    "Decodes one codeword starting at position; returns (graph data, end).");

	m.def(
	    "code_length",
	    [](const Graph& g, const TypeData& type, const AlphabetData& alphabets,
		   const ConfigData& config, bool theoretical) -> py::object {
		    const auto code = make_code(type, alphabets, config);
		    code.check(g);
		    const auto stats = itgm::codes::GraphStats::of(g);
		    if (theoretical) {
			    return py::float_(code.theoretical_length_of(stats));
		    }
		    return py::int_(code.length_of(stats));
	    },
	    py::arg("graph"), py::arg("graph_type"), py::arg("alphabets"),
	    py::arg("config"), py::arg("theoretical"),
	    "The codeword length of g, after checking that g fits the code.");

	m.def(
	    "find_instances",
	    [](const Graph& data, const Graph& pattern,
		   std::optional<std::uint64_t> limit) {
		    std::vector<Instance> found;
		    {
			    py::gil_scoped_release release;
			    found = itgm::compression::find_instances(data, pattern, limit);
		    }
		    return instance_data(found);
	    },
	    py::arg("data"), py::arg("pattern"), py::arg("limit"),
	    "Every instance of pattern in data, as (vertices, edges) pairs.");

	m.def(
	    "compressed_length",
	    [](const Graph& data, const Graph& pattern, std::vector<InstanceData> instances,
		   const std::string& mode, const std::optional<TypeData>& type,
		   const ConfigData& config, bool theoretical, bool check) {
		    using namespace itgm::compression;
		    const auto options = make_options<LengthOptions>(mode, type, config, check);
		    double length = 0;
		    {
			    py::gil_scoped_release release;
			    const auto list = make_instances(instances);
			    length =
			        theoretical
				        ? theoretical_compressed_length(data, pattern, list, options)
				        : static_cast<double>(
			                  compressed_length(data, pattern, list, options));
		    }
		    return length_object(length, theoretical);
	    },
	    py::arg("data"), py::arg("pattern"), py::arg("instances"), py::arg("mode"),
	    py::arg("graph_type"), py::arg("config"), py::arg("theoretical"),
	    py::arg("check"), "L(D | H) when compressing data by the instances.");

	m.def(
	    "select_instances",
	    [](const Graph& data, const Graph& pattern, std::vector<InstanceData> instances,
		   const std::string& mode, const std::optional<TypeData>& type,
		   const ConfigData& config, bool theoretical, bool check,
		   const std::string& method, const std::string& objective,
		   std::uint64_t limit) {
		    using namespace itgm::compression;
		    auto options = make_options<SelectOptions>(mode, type, config, check);
		    options.theoretical = theoretical;
		    options.method = method_from_name(method);
		    options.objective = objective_from_name(objective);
		    options.limit = limit;
		    Selection s;
		    {
			    py::gil_scoped_release release;
			    s = select_instances(data, pattern, make_instances(instances), options);
		    }
		    return py::make_tuple(instance_data(s.instances),
			                      length_object(s.length, theoretical),
			                      method_name(s.method), s.optimal);
	    },
	    py::arg("data"), py::arg("pattern"), py::arg("instances"), py::arg("mode"),
	    py::arg("graph_type"), py::arg("config"), py::arg("theoretical"),
	    py::arg("check"), py::arg("method"), py::arg("objective"), py::arg("limit"),
	    "The chosen instances, their length, the method that found them, and whether "
	    "they are proven best.");

	m.def(
	    "rank_subset",
	    [](std::vector<std::uint64_t> subset, std::uint64_t n) {
		    py::gil_scoped_release release;
		    const itgm::BigUint r = itgm::codes::rank_subset(std::move(subset), n);
		    return r.to_binary(r.bit_length());
	    },
	    py::arg("subset"), py::arg("n"),
	    "The lexicographic rank of a subset, in binary (empty for 0).");

	m.def(
	    "unrank_subset",
	    [](const std::string& rank, std::uint64_t n, std::uint64_t k) {
		    const itgm::BigUint r = itgm::BigUint::from_binary(rank);
		    py::gil_scoped_release release;
		    return itgm::codes::unrank_subset(r, n, k);
	    },
	    py::arg("rank"), py::arg("n"), py::arg("k"),
	    "The k-subset of 0 .. n-1 with the given rank (in binary), sorted.");
}

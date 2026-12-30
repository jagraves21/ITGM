// Python bindings for the itgad C++ library (module itgad._core).
//
// They take the graphs of itgm._core, which itgad/_backend.py makes. Long searches
// release the GIL and stop on Ctrl-C, as in itgm._core.
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <cstdint>
#include <optional>
#include <tuple>
#include <utility>
#include <vector>

#include "itgm/compression/find.hpp"
#include "itgm/graphs/graph.hpp"

#include "../module.hpp"
#include "itgad/errors.hpp"
#include "itgad/extra.hpp"
#include "itgad/near.hpp"

using namespace itgm_bindings;

PYBIND11_MODULE(_core, m) {
	m.doc() = "C++ backend for itgad";

	set_up_module();
	static PyObject* anomaly_error = nullptr;
	anomaly_error = py::object(py::module_::import("itgad.errors").attr("AnomalyError"))
	                    .release()
	                    .ptr();
	// This one is tried before those of set_up_module.
	py::register_local_exception_translator([](std::exception_ptr p) {
		try {
			if (p) {
				std::rethrow_exception(p);
			}
		} catch (const itgad::AnomalyError& e) {
			PyErr_SetString(anomaly_error, e.what());
		}
	});

	// The graphs come from there.
	py::module_::import("itgm._core");

	m.def(
	    "search",
	    [](const itgm::Graph& data, const itgm::Graph& norm, int max_changes,
		   bool extra, bool overlap, std::optional<std::uint64_t> limit) {
		    using Ints = std::vector<int>;
		    itgad::Coverage coverage;
		    std::vector<std::tuple<Ints, Ints, int>> matches;
		    std::vector<std::tuple<Ints, Ints, int, std::size_t>> extras;
		    {
			    py::gil_scoped_release release;
			    const auto found = itgm::compression::find_instances(data, norm, limit);
			    coverage = itgad::coverage_of(found);
			    if (max_changes > 0) {
				    for (auto& x : itgad::near_matches(data, norm, found, max_changes,
					                                   overlap, limit)) {
					    matches.emplace_back(std::move(x.vertices), std::move(x.edges),
						                     x.group);
				    }
			    }
			    if (extra) {
				    for (auto& x : itgad::extra_edges(data, norm, found, overlap)) {
					    extras.emplace_back(std::move(x.vertices), std::move(x.edges),
						                    x.extra, x.frequency);
				    }
			    }
		    }
		    return std::make_tuple(coverage.places, coverage.vertices,
			                       std::move(matches), std::move(extras));
	    },
	    py::arg("data"), py::arg("norm"), py::arg("max_changes"), py::arg("extra"),
	    py::arg("overlap"), py::arg("limit"),
	    "How many places have the norm, how many vertices they cover, the near matches "
	    "as (vertices, edges, group), and the extra edges as (vertices, edges, edge, "
	    "frequency).");
}

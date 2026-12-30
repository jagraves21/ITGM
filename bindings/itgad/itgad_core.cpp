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

#include "itgm/graphs/graph.hpp"

#include "../module.hpp"
#include "itgad/errors.hpp"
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
	    "near_matches",
	    [](const itgm::Graph& data, const itgm::Graph& norm, int max_changes,
		   bool overlap, std::optional<std::uint64_t> limit) {
		    itgad::NearMatches found;
		    {
			    py::gil_scoped_release release;
			    found = itgad::near_matches(data, norm, max_changes, overlap, limit);
		    }
		    std::vector<std::tuple<std::vector<int>, std::vector<int>, int>> matches;
		    matches.reserve(found.matches.size());
		    for (auto& x : found.matches) {
			    matches.emplace_back(std::move(x.vertices), std::move(x.edges),
				                     x.group);
		    }
		    return std::make_tuple(found.num_instances, found.num_covered,
			                       std::move(matches));
	    },
	    py::arg("data"), py::arg("norm"), py::arg("max_changes"), py::arg("overlap"),
	    py::arg("limit"),
	    "How many places have the norm, how many vertices they cover, and the near "
	    "matches as (vertices, edges, group).");
}

// Python bindings for the itgm C++ library (module itgm._core).
//
// This layer stays thin: it only exposes functions from cpp/include/itgm.
// The pure-Python backend in src/itgm/_pure must provide the same API.
#include <pybind11/pybind11.h>

#include "itgm/version.hpp"

namespace py = pybind11;

PYBIND11_MODULE(_core, m) {
	m.doc() = "C++ backend for itgm";
	m.def("version", &itgm::version, "Return the version of the C++ library.");
}

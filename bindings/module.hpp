// What every extension module of this package sets up when it is imported: itgm's
// exceptions, and stopping on Ctrl-C.
//
// Each extension has its own copy of the itgm library, so each does this for itself.
#pragma once

#include <pybind11/pybind11.h>

#include <exception>

#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"

namespace py = pybind11;

namespace itgm_bindings {

// The interrupt check installed while Python runs: raises KeyboardInterrupt (or
// whatever a signal handler raised) inside the C++ computation.
inline void check_signals() {
	py::gil_scoped_acquire gil;
	if (PyErr_CheckSignals() != 0) {
		throw py::error_already_set();
	}
}

inline void set_up_module() {
	// C++ exceptions become the Python classes in itgm.errors, most derived first.
	// The classes are kept for the life of the process.
	static PyObject* graph_error = nullptr;
	static PyObject* graph_type_error = nullptr;
	static PyObject* format_error = nullptr;
	static PyObject* code_error = nullptr;
	static PyObject* decode_error = nullptr;
	static PyObject* compression_error = nullptr;
	static PyObject* mining_error = nullptr;
	{
		py::module_ errors = py::module_::import("itgm.errors");
		graph_error = py::object(errors.attr("GraphError")).release().ptr();
		graph_type_error = py::object(errors.attr("GraphTypeError")).release().ptr();
		format_error = py::object(errors.attr("FormatError")).release().ptr();
		code_error = py::object(errors.attr("CodeError")).release().ptr();
		decode_error = py::object(errors.attr("DecodeError")).release().ptr();
		compression_error = py::object(errors.attr("CompressionError")).release().ptr();
		mining_error = py::object(errors.attr("MiningError")).release().ptr();
	}
	py::register_local_exception_translator([](std::exception_ptr p) {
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
		} catch (const itgm::MiningError& e) {
			PyErr_SetString(mining_error, e.what());
		} catch (const itgm::Error& e) {
			PyErr_SetString(PyExc_ValueError, e.what());
		}
	});

	itgm::set_interrupt_check(&check_signals);
}

} // namespace itgm_bindings

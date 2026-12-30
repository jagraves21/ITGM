// itgad/errors.hpp -- the exception thrown by itgad, mirroring itgad.errors in Python.
#pragma once

#include "itgm/errors.hpp"

namespace itgad {

// An option is invalid, or the norm cannot be used to look for anomalies.
class AnomalyError : public itgm::Error {
public:
	using Error::Error;
};

} // namespace itgad

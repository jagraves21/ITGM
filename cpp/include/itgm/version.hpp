// itgm/version.hpp -- library version information.
#pragma once

#include <string>

// The build system passes the version from the top-level VERSION file as the
// bare token ITGM_VERSION_RAW (e.g. 0.0.1); it is turned into a string here so
// that no quoting has to survive the compiler command line on any platform.
#ifndef ITGM_VERSION_RAW
#error "ITGM_VERSION_RAW must be defined by the build system"
#endif

#define ITGM_DETAIL_STRINGIFY_(x) #x
#define ITGM_DETAIL_STRINGIFY(x) ITGM_DETAIL_STRINGIFY_(x)
#define ITGM_VERSION_STRING ITGM_DETAIL_STRINGIFY(ITGM_VERSION_RAW)

namespace itgm {

// Returns the library version, e.g. "0.0.1".
std::string version();

} // namespace itgm

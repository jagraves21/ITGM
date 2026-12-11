# Standalone build of the itgm C++ library (and, from phase 6, its command-line
# tools). The Python extension is built separately by setup.py from the same
# sources; this CMake project is for C++ users and for the C++ test suite.
#
#   cmake -S cpp -B build
#   cmake --build build
#   ctest --test-dir build --output-on-failure
cmake_minimum_required(VERSION 3.20)

file(READ "${CMAKE_CURRENT_SOURCE_DIR}/../VERSION" ITGM_VERSION)
string(STRIP "${ITGM_VERSION}" ITGM_VERSION)

project(itgm VERSION ${ITGM_VERSION} LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

option(ITGM_BUILD_TESTS "Build the itgm C++ test suite" ${PROJECT_IS_TOP_LEVEL})

file(GLOB_RECURSE ITGM_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp")
add_library(itgm ${ITGM_SOURCES})
add_library(itgm::itgm ALIAS itgm)
target_include_directories(itgm PUBLIC
	$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
	$<INSTALL_INTERFACE:include>
)
target_compile_definitions(itgm PUBLIC ITGM_VERSION_RAW=${ITGM_VERSION})
if(MSVC)
	target_compile_options(itgm PRIVATE /W4)
else()
	target_compile_options(itgm PRIVATE -Wall -Wextra -Wpedantic)
endif()

if(ITGM_BUILD_TESTS)
	enable_testing()
	add_subdirectory(tests)
endif()

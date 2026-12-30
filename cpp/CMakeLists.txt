# Standalone build of the itgm and itgad C++ libraries and the command-line tools. The Python
# extension is built separately by setup.py from the library sources (not the
# tools); this CMake project is for C++ users and for the C++ test suite.
#
#   cmake -S cpp -B build
#   cmake --build build
#   ctest --test-dir build --output-on-failure
#   cmake --install build --prefix ~/.local
cmake_minimum_required(VERSION 3.20)

file(READ "${CMAKE_CURRENT_SOURCE_DIR}/../VERSION" ITGM_VERSION)
string(STRIP "${ITGM_VERSION}" ITGM_VERSION)

# std::filesystem needs macOS 10.15 or later (the Python extension targets it too).
if(NOT CMAKE_OSX_DEPLOYMENT_TARGET)
	set(CMAKE_OSX_DEPLOYMENT_TARGET 10.15 CACHE STRING "Minimum macOS version")
endif()

project(itgm VERSION ${ITGM_VERSION} LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
	set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(ITGM_BUILD_TESTS "Build the itgm C++ test suite" ${PROJECT_IS_TOP_LEVEL})
option(ITGM_BUILD_TOOLS "Build the itgm command-line tools" ON)
option(ITGM_BUILD_BENCHMARKS "Build the itgm benchmark runner" ${PROJECT_IS_TOP_LEVEL})
option(ITGM_WARNINGS_AS_ERRORS "Treat compiler warnings as errors" ${PROJECT_IS_TOP_LEVEL})

# Every warning that points at a mistake, for strictly standard C++ (compiler extensions
# are off above, which is what -ansi does for older standards). setup.py has the same
# lists for the Python extensions. -Wuseless-cast is left out: it complains about casts
# that other systems need, where the types differ. So is -Wnull-dereference: GCC's
# optimizer reports pointers that cannot be null, in the standard library and in our
# code, because it does not see what rules it out.
set(ITGM_WARNINGS
	-Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wsign-conversion -Wdouble-promotion
	-Wformat=2 -Wcast-align -Wcast-qual -Wold-style-cast -Wnon-virtual-dtor
	-Woverloaded-virtual -Wundef -Wextra-semi -Wimplicit-fallthrough
	-Wzero-as-null-pointer-constant -Wredundant-decls
)
set(ITGM_GCC_WARNINGS -Wduplicated-cond -Wduplicated-branches -Wlogical-op)

function(itgm_warnings target)
	if(MSVC)
		target_compile_options(${target} PRIVATE /W4 /permissive-)
		if(ITGM_WARNINGS_AS_ERRORS)
			target_compile_options(${target} PRIVATE /WX)
		endif()
	else()
		target_compile_options(${target} PRIVATE ${ITGM_WARNINGS})
		if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
			target_compile_options(${target} PRIVATE ${ITGM_GCC_WARNINGS})
		endif()
		if(ITGM_WARNINGS_AS_ERRORS)
			target_compile_options(${target} PRIVATE -Werror)
		endif()
	endif()
endfunction()

# -- the libraries ----------------------------------------------------------------
file(GLOB_RECURSE ITGM_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/itgm/*.cpp")
add_library(itgm ${ITGM_SOURCES})
add_library(itgm::itgm ALIAS itgm)
target_include_directories(itgm PUBLIC
	$<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
	$<INSTALL_INTERFACE:include>
)
target_compile_definitions(itgm PUBLIC ITGM_VERSION_RAW=${ITGM_VERSION})
target_compile_features(itgm PUBLIC cxx_std_17)
itgm_warnings(itgm)

# itgad looks for anomalies with itgm, and is a library of its own.
file(GLOB_RECURSE ITGAD_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/itgad/*.cpp")
add_library(itgad ${ITGAD_SOURCES})
add_library(itgm::itgad ALIAS itgad)
target_link_libraries(itgad PUBLIC itgm::itgm)
itgm_warnings(itgad)

include(GNUInstallDirs)
install(TARGETS itgm itgad EXPORT itgmTargets
	ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
	LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
)
install(DIRECTORY include/ DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
install(EXPORT itgmTargets NAMESPACE itgm:: FILE itgmConfig.cmake
	DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/itgm
)

# -- the command-line tools ---------------------------------------------------------
# "itgm", one "itgm-<command>" per command, and "itgad", as the Python package installs.
set(ITGM_COMMANDS
	convert info encode length decode score compress decompress instances mine results
)
if(ITGM_BUILD_TOOLS OR ITGM_BUILD_TESTS)
	file(GLOB ITGM_CLI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/tools/cli/*.cpp")
	add_library(itgm_cli STATIC ${ITGM_CLI_SOURCES})
	add_library(itgm::cli ALIAS itgm_cli)
	target_include_directories(itgm_cli PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/tools")
	target_link_libraries(itgm_cli PUBLIC itgm::itgm)
	itgm_warnings(itgm_cli)

	add_library(itgad_cli STATIC tools/itgad/cli.cpp)
	add_library(itgad::cli ALIAS itgad_cli)
	target_link_libraries(itgad_cli PUBLIC itgm::cli itgm::itgad)
	itgm_warnings(itgad_cli)
endif()
if(ITGM_BUILD_TOOLS)
	add_executable(itgm_tool tools/main.cpp)
	set_target_properties(itgm_tool PROPERTIES OUTPUT_NAME itgm)
	target_link_libraries(itgm_tool PRIVATE itgm::cli)
	itgm_warnings(itgm_tool)
	set(ITGM_TOOL_TARGETS itgm_tool)
	foreach(command IN LISTS ITGM_COMMANDS)
		add_executable(itgm-${command} tools/main.cpp)
		target_compile_definitions(itgm-${command} PRIVATE ITGM_COMMAND="${command}")
		target_link_libraries(itgm-${command} PRIVATE itgm::cli)
		itgm_warnings(itgm-${command})
		list(APPEND ITGM_TOOL_TARGETS itgm-${command})
	endforeach()
	add_executable(itgad_tool tools/itgad/main.cpp)
	set_target_properties(itgad_tool PROPERTIES OUTPUT_NAME itgad)
	target_link_libraries(itgad_tool PRIVATE itgad::cli)
	itgm_warnings(itgad_tool)
	list(APPEND ITGM_TOOL_TARGETS itgad_tool)
	install(TARGETS ${ITGM_TOOL_TARGETS} RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
endif()

# -- benchmarks -----------------------------------------------------------------------
if(ITGM_BUILD_BENCHMARKS)
	add_subdirectory(benchmarks)
endif()

# -- tests ----------------------------------------------------------------------------
if(ITGM_BUILD_TESTS)
	enable_testing()
	add_subdirectory(tests)
	# Smoke tests of the executables themselves, run from the repository root.
	get_filename_component(ITGM_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/.." ABSOLUTE)
	if(ITGM_BUILD_TOOLS)
		add_test(NAME tools__itgm_info
			COMMAND itgm_tool info docs/examples/graph/graph.itgm
			WORKING_DIRECTORY "${ITGM_ROOT}")
		set_tests_properties(tools__itgm_info PROPERTIES
			PASS_REGULAR_EXPRESSION "edges      5 undirected, 0 directed")
		add_test(NAME tools__itgm_encode
			COMMAND itgm-encode docs/examples/graph/graph.itgm
			WORKING_DIRECTORY "${ITGM_ROOT}")
		set_tests_properties(tools__itgm_encode PROPERTIES
			PASS_REGULAR_EXPRESSION "^0111001110011100100001000010110110111101")
	endif()
	if(ITGM_BUILD_BENCHMARKS)
		add_test(NAME benchmarks__smoke
			COMMAND itgm_bench_codes tests/itgm/cli/examples --repeat 1
			WORKING_DIRECTORY "${ITGM_ROOT}")
		set_tests_properties(benchmarks__smoke PROPERTIES
			PASS_REGULAR_EXPRESSION "cpp,decode,")
	endif()
endif()

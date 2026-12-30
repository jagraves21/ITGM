# C++ test suite. Test files mirror the library sources:
#   cpp/src/itgm/<path>/<name>.cpp  ->  cpp/tests/itgm/<path>/test_<name>.cpp
#   cpp/src/itgad/<name>.cpp     ->  cpp/tests/itgad/test_<name>.cpp
#   cpp/tools/cli/args.cpp       ->  cpp/tests/itgm/cli/test_args.cpp
#   the other cpp/tools/cli files ->  cpp/tests/itgm/cli/test_cli.cpp
#   cpp/tools/itgad/cli.cpp      ->  cpp/tests/itgad/test_cli.cpp
# Each test file becomes its own executable and ctest entry. Tests read the
# shared JSON test vectors (also used by pytest) from ITGM_TEST_VECTORS_DIR, with
# nlohmann/json; only the tests use it, never the library.
# doctest and nlohmann/json come from the system when installed (for example the
# doctest-dev and nlohmann-json3-dev packages), and are downloaded otherwise.
include(FetchContent)
find_package(doctest QUIET)
if(NOT TARGET doctest::doctest)
	FetchContent_Declare(
		doctest
		URL https://github.com/doctest/doctest/archive/refs/tags/v2.5.3.tar.gz
		DOWNLOAD_EXTRACT_TIMESTAMP TRUE
	)
	FetchContent_MakeAvailable(doctest)
endif()
find_package(nlohmann_json 3.11 QUIET)
if(NOT TARGET nlohmann_json::nlohmann_json)
	FetchContent_Declare(
		nlohmann_json
		URL https://github.com/nlohmann/json/releases/download/v3.12.0/json.tar.xz
		DOWNLOAD_EXTRACT_TIMESTAMP TRUE
	)
	set(JSON_Install OFF CACHE INTERNAL "")
	FetchContent_MakeAvailable(nlohmann_json)
endif()

# Not our code, so no warnings about its headers.
foreach(library IN ITEMS doctest nlohmann_json)
	if(TARGET ${library})
		get_target_property(folders ${library} INTERFACE_INCLUDE_DIRECTORIES)
		set_target_properties(${library} PROPERTIES
			INTERFACE_SYSTEM_INCLUDE_DIRECTORIES "${folders}")
	endif()
endforeach()

add_library(itgm_test_main STATIC main.cpp)
target_link_libraries(itgm_test_main PUBLIC doctest::doctest)

get_filename_component(ITGM_REPO_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)

file(GLOB_RECURSE ITGM_TEST_SOURCES CONFIGURE_DEPENDS
	"${CMAKE_CURRENT_SOURCE_DIR}/itgm/test_*.cpp"
	"${CMAKE_CURRENT_SOURCE_DIR}/itgad/test_*.cpp"
)

foreach(test_source IN LISTS ITGM_TEST_SOURCES)
	file(RELATIVE_PATH rel "${CMAKE_CURRENT_SOURCE_DIR}" "${test_source}")
	string(REGEX REPLACE "\\.cpp$" "" test_name "${rel}")
	string(REPLACE "/" "__" test_name "${test_name}")
	add_executable(${test_name} "${test_source}")
	target_link_libraries(${test_name} PRIVATE
		itgm::itgm itgm::itgad itgad::cli itgm_test_main nlohmann_json::nlohmann_json
	)
	target_include_directories(${test_name} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
	itgm_warnings(${test_name})
	target_compile_definitions(${test_name} PRIVATE
		ITGM_REPO_ROOT="${ITGM_REPO_ROOT}"
		ITGM_TEST_VECTORS_DIR="${ITGM_REPO_ROOT}/tests/vectors"
		ITGM_TEST_OUTPUT_DIR="${CMAKE_CURRENT_BINARY_DIR}"
	)
	add_test(NAME ${test_name} COMMAND ${test_name})
endforeach()

# The examples of docs/guide/cpp.md (docs/guide/cpp/<name>.cpp): each must build
# and print what the page shows (<name>.txt), run from the repository root. The
# doc_examples target builds only these; their ctest names start with "docs__".
add_custom_target(doc_examples)
file(GLOB ITGM_DOC_EXAMPLES CONFIGURE_DEPENDS "${ITGM_REPO_ROOT}/docs/guide/cpp/*.cpp")
foreach(example IN LISTS ITGM_DOC_EXAMPLES)
	get_filename_component(name "${example}" NAME_WE)
	add_executable(doc_example_${name} "${example}")
	add_dependencies(doc_examples doc_example_${name})
	target_link_libraries(doc_example_${name} PRIVATE itgm::itgm itgm::itgad)
	itgm_warnings(doc_example_${name})
	add_test(
		NAME docs__guide__cpp__${name}
		COMMAND "${CMAKE_COMMAND}"
			"-DPROGRAM=$<TARGET_FILE:doc_example_${name}>"
			"-DEXPECTED=${ITGM_REPO_ROOT}/docs/guide/cpp/${name}.txt"
			-P "${CMAKE_CURRENT_SOURCE_DIR}/run_example.cmake"
		WORKING_DIRECTORY "${ITGM_REPO_ROOT}"
	)
endforeach()

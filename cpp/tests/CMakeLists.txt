# C++ test suite. Test files mirror the library sources:
#   cpp/src/itgm/<path>/<name>.cpp  ->  cpp/tests/itgm/<path>/test_<name>.cpp
# Each test file becomes its own executable and ctest entry. Tests can read the
# shared JSON test vectors (also used by pytest) from ITGM_TEST_VECTORS_DIR.
include(FetchContent)
FetchContent_Declare(
	doctest
	URL https://github.com/doctest/doctest/archive/refs/tags/v2.5.3.tar.gz
	DOWNLOAD_EXTRACT_TIMESTAMP TRUE
)
FetchContent_MakeAvailable(doctest)

get_filename_component(ITGM_REPO_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../.." ABSOLUTE)

file(GLOB_RECURSE ITGM_TEST_SOURCES CONFIGURE_DEPENDS
	"${CMAKE_CURRENT_SOURCE_DIR}/itgm/test_*.cpp"
)

foreach(test_source IN LISTS ITGM_TEST_SOURCES)
	file(RELATIVE_PATH rel "${CMAKE_CURRENT_SOURCE_DIR}" "${test_source}")
	string(REGEX REPLACE "\\.cpp$" "" test_name "${rel}")
	string(REPLACE "/" "__" test_name "${test_name}")
	add_executable(${test_name} "${test_source}")
	target_link_libraries(${test_name} PRIVATE itgm::itgm doctest::doctest_with_main)
	target_compile_definitions(${test_name} PRIVATE
		ITGM_REPO_ROOT="${ITGM_REPO_ROOT}"
		ITGM_TEST_VECTORS_DIR="${ITGM_REPO_ROOT}/tests/vectors"
	)
	add_test(NAME ${test_name} COMMAND ${test_name})
endforeach()

# The benchmark runner: times the graph codes on the graphs that
# benchmarks/make_graphs.py writes. See benchmarks/README.md.
add_executable(itgm_bench_codes bench_codes.cpp)
set_target_properties(itgm_bench_codes PROPERTIES OUTPUT_NAME itgm-bench-codes)
target_link_libraries(itgm_bench_codes PRIVATE itgm::itgm)
itgm_warnings(itgm_bench_codes)

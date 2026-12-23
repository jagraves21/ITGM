# The benchmark runners: they time the library on the graphs that
# benchmarks/make_graphs.py writes. See benchmarks/README.md.
foreach(name codes compression)
	add_executable(itgm_bench_${name} bench_${name}.cpp)
	set_target_properties(itgm_bench_${name} PROPERTIES
		OUTPUT_NAME itgm-bench-${name})
	target_link_libraries(itgm_bench_${name} PRIVATE itgm::itgm)
	itgm_warnings(itgm_bench_${name})
endforeach()

# Runs PROGRAM and checks that it prints the contents of EXPECTED.
#   cmake -DPROGRAM=<exe> -DEXPECTED=<file> -P run_example.cmake
execute_process(
	COMMAND "${PROGRAM}"
	OUTPUT_VARIABLE actual
	ERROR_VARIABLE errors
	RESULT_VARIABLE status
)
file(READ "${EXPECTED}" expected)
string(REPLACE "\r\n" "\n" actual "${actual}")
string(REPLACE "\r\n" "\n" expected "${expected}")
if(NOT status EQUAL 0)
	message(FATAL_ERROR "${PROGRAM} exited with ${status}:\n${errors}")
endif()
if(NOT actual STREQUAL expected)
	message(FATAL_ERROR "${PROGRAM} printed:\n${actual}\nexpected:\n${expected}")
endif()

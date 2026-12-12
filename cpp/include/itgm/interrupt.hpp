// itgm/interrupt.hpp -- stopping long computations from outside.
//
// The canonical form search and big-integer ranking can run for seconds. They
// poll now and then; when an interrupt check is installed, a poll calls it every
// so often, and the check may throw to stop the computation. The Python bindings
// install one that raises KeyboardInterrupt on Ctrl-C. The C++ tools install none.
#pragma once

#include <cstdint>

namespace itgm {

using InterruptCheck = void (*)();

// Installs check (nullptr removes it) for every thread.
void set_interrupt_check(InterruptCheck check);

namespace detail {

void call_interrupt_check();

// Calls the installed check once every 256 polls on this thread.
inline void poll_interrupt() {
	thread_local std::uint32_t polls = 0;
	if ((++polls & 0xffU) == 0) {
		call_interrupt_check();
	}
}

} // namespace detail
} // namespace itgm

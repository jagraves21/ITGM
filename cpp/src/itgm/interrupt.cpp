#include "itgm/interrupt.hpp"

#include <atomic>

namespace itgm {

namespace {
std::atomic<InterruptCheck> installed{nullptr};
} // namespace

void set_interrupt_check(InterruptCheck check) {
	installed.store(check);
}

namespace detail {

void call_interrupt_check() {
	if (InterruptCheck check = installed.load()) {
		check();
	}
}

} // namespace detail
} // namespace itgm

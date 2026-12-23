// Shared by the benchmark runners: timing a function.
#pragma once

#include <algorithm>
#include <chrono>
#include <cstddef>
#include <functional>
#include <vector>

namespace itgm_bench {

// A sink the optimizer cannot see through, so timed results are not discarded.
inline volatile std::size_t sink = 0;

inline double run_once(const std::function<void()>& run) {
	const auto start = std::chrono::steady_clock::now();
	run();
	const auto stop = std::chrono::steady_clock::now();
	return std::chrono::duration<double>(stop - start).count();
}

// The median time of repeat runs, or the time of one that takes longer than
// max_seconds.
inline double median_seconds(const std::function<void()>& run, int repeat,
                             double max_seconds) {
	std::vector<double> times{run_once(run)};
	if (times.front() <= max_seconds) {
		times.clear();
		for (int i = 0; i < repeat; ++i) {
			times.push_back(run_once(run));
		}
	}
	std::sort(times.begin(), times.end());
	const std::size_t n = times.size();
	return n % 2 ? times[n / 2] : (times[n / 2 - 1] + times[n / 2]) / 2;
}

} // namespace itgm_bench

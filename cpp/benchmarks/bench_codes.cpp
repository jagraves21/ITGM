// itgm-bench-codes -- times the graph codes of the C++ library on the benchmark
// graphs, like benchmarks/bench_codes.py does for Python.
//
//     itgm-bench-codes [FOLDER] [--repeat N] [--max-vertices N] [--max-seconds S]
//
// For each .itgm file in FOLDER (default benchmarks/graphs), under the graph's
// minimal type and the default code settings, it times the exact codeword
// length, the theoretical length, the canonical form, encoding and decoding, and
// prints CSV rows "backend,operation,family,vertices,edges,seconds" to stdout.
// Each time is the median of N runs (default 5); an operation whose first run
// takes longer than S seconds (default 10) is timed once.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <functional>
#include <iostream>
#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/graph_code.hpp"
#include "itgm/io/native.hpp"

namespace {

namespace fs = std::filesystem;
using itgm::Graph;
using itgm::codes::GraphCode;

// A sink the optimizer cannot see through, so timed results are not discarded.
volatile std::size_t sink = 0;

double run_once(const std::function<void()>& run) {
	const auto start = std::chrono::steady_clock::now();
	run();
	const auto stop = std::chrono::steady_clock::now();
	return std::chrono::duration<double>(stop - start).count();
}

double median_seconds(const std::function<void()>& run, int repeat,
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

// The n of "<family>-n<n>-d<d>".
long vertices_in_name(const std::string& stem) {
	const auto at = stem.find("-n");
	return at == std::string::npos ? 0 : std::atol(stem.c_str() + at + 2);
}

int usage(const char* message) {
	std::cerr << "usage: itgm-bench-codes [FOLDER] [--repeat N] [--max-vertices N] "
	             "[--max-seconds S]\n"
	          << "itgm-bench-codes: error: " << message << "\n";
	return 2;
}

} // namespace

int main(int argc, char** argv) {
	fs::path folder = "benchmarks/graphs";
	int repeat = 5;
	long max_vertices = -1;
	double max_seconds = 10.0;
	for (int i = 1; i < argc; ++i) {
		const std::string arg = argv[i];
		auto value = [&]() -> const char* {
			return i + 1 < argc ? argv[++i] : nullptr;
		};
		if (arg == "-h" || arg == "--help") {
			std::cout << "usage: itgm-bench-codes [FOLDER] [--repeat N] "
			             "[--max-vertices N] [--max-seconds S]\n\n"
			             "Times the graph codes on the .itgm files in FOLDER (default "
			             "benchmarks/graphs)\nand prints CSV to stdout.\n";
			return 0;
		} else if (arg == "--repeat") {
			const char* v = value();
			if (!v || (repeat = std::atoi(v)) < 1) {
				return usage("--repeat needs a number >= 1");
			}
		} else if (arg == "--max-vertices") {
			const char* v = value();
			if (!v) {
				return usage("--max-vertices needs a number");
			}
			max_vertices = std::atol(v);
		} else if (arg == "--max-seconds") {
			const char* v = value();
			if (!v) {
				return usage("--max-seconds needs a number");
			}
			max_seconds = std::atof(v);
		} else if (!arg.empty() && arg[0] == '-') {
			return usage(("unrecognized argument " + arg).c_str());
		} else {
			folder = arg;
		}
	}

	std::vector<fs::path> files;
	std::error_code ec;
	for (const auto& entry : fs::directory_iterator(folder, ec)) {
		if (entry.path().extension() == ".itgm") {
			files.push_back(entry.path());
		}
	}
	if (ec || files.empty()) {
		std::cerr << "itgm-bench-codes: no .itgm files in " << folder.string()
		          << "; run benchmarks/make_graphs.py first\n";
		return 1;
	}
	std::sort(files.begin(), files.end());

	std::cout << "backend,operation,family,vertices,edges,seconds\n";
	try {
		for (const fs::path& path : files) {
			const std::string stem = path.stem().string();
			if (max_vertices >= 0 && vertices_in_name(stem) > max_vertices) {
				continue;
			}
			std::cerr << path.filename().string() << "\n";
			const Graph g = itgm::io::read_graph(path.string());
			const GraphCode code(g.minimal_type(), g.alphabets());
			const itgm::codes::Bits bits = code.encode(g);
			const std::string family = stem.substr(0, stem.find('-'));
			const std::vector<std::pair<const char*, std::function<void()>>> ops = {
			    {"length", [&] { sink = sink + code.length(g); }},
			    {"theoretical",
				 [&] {
				     sink = sink + static_cast<std::size_t>(code.theoretical_length(g));
			     }},
			    {"canonical",
				 [&] { sink = sink + itgm::codes::canonical_graph(g).num_edges(); }},
			    {"encode", [&] { sink = sink + code.encode(g).size(); }},
			    {"decode", [&] { sink = sink + code.decode(bits).num_edges(); }},
			};
			for (const auto& [name, run] : ops) {
				char seconds[32];
				std::snprintf(seconds, sizeof seconds, "%.6g",
				              median_seconds(run, repeat, max_seconds));
				std::cout << "cpp," << name << "," << family << "," << g.num_vertices()
				          << "," << g.num_edges() << "," << seconds << "\n";
				std::cout.flush();
			}
		}
	} catch (const std::exception& e) {
		std::cerr << "itgm-bench-codes: error: " << e.what() << "\n";
		return 1;
	}
	return 0;
}

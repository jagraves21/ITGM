// itgm-bench-compression -- times compression, finding and selecting instances in
// the C++ library, on the graphs of benchmarks/bench_compression.py.
//
//     itgm-bench-compression [FOLDER] [--repeat N]
//
// FOLDER (default benchmarks/graphs/planted) holds pattern.itgm, path.itgm and, for
// each size, planted-n<vertices>.itgm and .instances, as the --write option of that
// script writes them. For each data graph it times
// compress, compressed_length (without and with checks) and decompress on the
// planted instances in every mode, and then finding every instance of path.itgm and
// choosing among them by each heuristic, in the lossless mode. It prints CSV rows
// "backend,operation,mode,vertices,edges,seconds" to stdout, and to stderr how many
// instances were chosen. Each time is the median of N runs (default 5).
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <functional>
#include <iostream>
#include <string>
#include <vector>

#include "itgm/compression/compress.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/compression/length.hpp"
#include "itgm/compression/select.hpp"
#include "itgm/io/instances.hpp"
#include "itgm/io/native.hpp"

#include "timing.hpp"

namespace {

namespace fs = std::filesystem;
using namespace itgm::compression;
using itgm::Graph;
using itgm_bench::sink;

int usage(const char* message) {
	std::cerr << "usage: itgm-bench-compression [FOLDER] [--repeat N]\n"
	          << "itgm-bench-compression: error: " << message << "\n";
	return 2;
}

class Bench {
public:
	Bench(const Graph& data, int repeat) : data_(data), repeat_(repeat) {}

	void time(const char* operation, const char* mode,
	          const std::function<void()>& run) const {
		char seconds[32];
		std::snprintf(seconds, sizeof seconds, "%.6g",
		              itgm_bench::median_seconds(run, repeat_, 10));
		std::cout << "cpp," << operation << "," << mode << "," << data_.num_vertices()
		          << "," << data_.num_edges() << "," << seconds << "\n";
		std::cout.flush();
	}

	void compression(const Graph& pattern,
	                 const std::vector<Instance>& instances) const {
		for (Mode mode : modes) {
			LengthOptions options;
			options.mode = mode;
			LengthOptions unchecked = options;
			unchecked.check = false;
			const char* name = mode_name(mode);
			const auto length = [&](const LengthOptions& how) {
				sink = sink + compressed_length(data_, pattern, instances, how);
			};
			time("compress", name, [&] {
				sink = sink +
				       compress(data_, pattern, instances, options).graph.num_edges();
			});
			time("length", name, [&] { length(unchecked); });
			time("checked length", name, [&] { length(options); });
			if (mode == Mode::lossless) {
				const Compressed c = compress(data_, pattern, instances, options);
				time("decompress", name,
				     [&] { sink = sink + c.decompress().num_edges(); });
			}
		}
	}

	void selection(const Graph& pattern) const {
		const char* mode = mode_name(Mode::lossless);
		time("find", mode,
		     [&] { sink = sink + find_instances(data_, pattern).size(); });
		const std::vector<Instance> found = find_instances(data_, pattern);
		for (Method method : {Method::greedy, Method::swaps, Method::auto_}) {
			SelectOptions options;
			options.method = method;
			Selection s;
			time(method_name(method), mode,
			     [&] { s = select_instances(data_, pattern, found, options); });
			std::cerr << method_name(method) << " chose " << s.instances.size()
			          << " of " << found.size() << " instances: L(D|H) is "
			          << static_cast<std::uint64_t>(s.length) << "\n";
		}
	}

private:
	const Graph& data_;
	int repeat_;
};

} // namespace

int main(int argc, char** argv) {
	fs::path folder = "benchmarks/graphs/planted";
	int repeat = 5;
	for (int i = 1; i < argc; ++i) {
		const std::string arg = argv[i];
		if (arg == "--repeat") {
			if (i + 1 == argc || (repeat = std::atoi(argv[++i])) < 1) {
				return usage("--repeat needs a number >= 1");
			}
		} else if (!arg.empty() && arg[0] == '-') {
			return usage(("unrecognized argument " + arg).c_str());
		} else {
			folder = arg;
		}
	}
	std::vector<std::pair<std::uintmax_t, fs::path>> files; // smallest first
	std::error_code ec;
	for (const auto& entry : fs::directory_iterator(folder, ec)) {
		if (entry.path().stem().string().rfind("planted-", 0) == 0 &&
		    entry.path().extension() == ".itgm") {
			files.emplace_back(entry.file_size(), entry.path());
		}
	}
	if (ec || files.empty()) {
		std::cerr << "itgm-bench-compression: no planted-*.itgm files in "
		          << folder.string()
		          << "; run benchmarks/bench_compression.py --write first\n";
		return 1;
	}
	std::sort(files.begin(), files.end());

	std::cout << "backend,operation,mode,vertices,edges,seconds\n";
	try {
		const Graph pattern = itgm::io::read_graph((folder / "pattern.itgm").string());
		const Graph path = itgm::io::read_graph((folder / "path.itgm").string());
		for (const auto& [size, file] : files) {
			std::cerr << file.filename().string() << "\n";
			const Graph data = itgm::io::read_graph(file.string());
			fs::path list = file;
			list.replace_extension(".instances");
			const Bench bench(data, repeat);
			bench.compression(pattern,
			                  itgm::io::read_instances(list.string(), data, pattern));
			bench.selection(path);
		}
	} catch (const std::exception& e) {
		std::cerr << "itgm-bench-compression: error: " << e.what() << "\n";
		return 1;
	}
	return 0;
}

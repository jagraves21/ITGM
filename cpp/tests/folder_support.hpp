// Helpers for the tests of results folders.
#pragma once

#include <filesystem>
#include <fstream>
#include <map>
#include <string>

#include "itgm/detail/files.hpp"
#include "itgm/mining/miner.hpp"

#include "mining_support.hpp"

namespace itgm_test {

// A new empty folder, removed at the end of the test.
class TempFolder {
public:
	explicit TempFolder(const std::string& name)
	    : path_(std::filesystem::path(ITGM_TEST_OUTPUT_DIR) / ("folder_" + name)) {
		path_.make_preferred(); // as in the messages
		std::filesystem::remove_all(path_);
		std::filesystem::create_directories(path_);
	}
	~TempFolder() {
		std::error_code error;
		std::filesystem::remove_all(path_, error);
	}
	TempFolder(const TempFolder&) = delete;
	TempFolder& operator=(const TempFolder&) = delete;

	std::filesystem::path operator/(const std::string& name) const {
		return path_ / name;
	}

private:
	std::filesystem::path path_;
};

// Takes the hooks away at the end of the test.
struct HookGuard {
	~HookGuard() {
		itgm::detail::file_hooks() = {};
	}
};

using Contents = std::map<std::string, std::string>;

inline Contents contents(const std::filesystem::path& folder) {
	Contents out;
	for (const auto& path : itgm::detail::list_folder(folder)) {
		out[path.filename().string()] = itgm::detail::read_file(path);
	}
	return out;
}

inline void write_file(const std::filesystem::path& path, const std::string& data) {
	std::ofstream(path, std::ios::binary) << data;
}

// Replaces the first old in a file.
inline void swap_text(const std::filesystem::path& path, const std::string& old,
                      const std::string& text) {
	std::string data = itgm::detail::read_file(path);
	const auto at = data.find(old);
	REQUIRE(at != std::string::npos);
	write_file(path, data.replace(at, old.size(), text));
}

// The message of the itgm error that call throws, or "no error".
template <typename Call>
std::string error_of(Call call) {
	try {
		call();
	} catch (const itgm::Error& e) {
		return e.what();
	}
	return "no error";
}

inline bool has(const std::string& text, const std::string& part) {
	return text.find(part) != std::string::npos;
}

// Two triangles and a tail, with two vertex labels.
inline itgm::Graph folder_data() {
	return graph_from(
	    "itgm graph 1\ngraph 8\nv 0 0\nv 1 1\nv 2 0\nv 3 0\nv 4 1\nv 5 0\n"
	    "v 6 1\nv 7 1\nu 0 1\nu 1 2\nu 0 2\nu 2 3\nu 3 4\nu 4 5\nu 3 5\n"
	    "u 5 6\nu 6 7\n");
}

// Three graphs: a triangle with a tail, two triangles that share a vertex, and one
// vertex. The first two are not alike.
inline itgm::Dataset folder_collection() {
	return dataset_from(
	    "itgm dataset 1\n"
	    "graph 4\nv 0 0\nv 1 1\nv 2 0\nv 3 1\nu 0 1\nu 1 2\nu 0 2\nu 2 3\n"
	    "graph 5\nv 0 1\nv 1 0\nv 2 0\nv 3 0\nv 4 1\nu 0 1\nu 1 2\nu 0 2\n"
	    "u 2 3\nu 3 4\nu 2 4\n"
	    "graph 1\nv 0 1\n");
}

inline void check_same(const itgm::mining::MinedPattern& a,
                       const itgm::mining::MinedPattern& b) {
	CHECK(a.id == b.id);
	CHECK(*a.graph == *b.graph);
	CHECK(a.size == b.size);
	CHECK(a.pattern_length == b.pattern_length);
	CHECK(a.data_length == b.data_length);
	CHECK(a.uncompressed == b.uncompressed);
	CHECK(a.num_instances == b.num_instances);
	CHECK(a.optimal == b.optimal);
	CHECK(a.instances == b.instances);
	CHECK(a.importance == b.importance);
	CHECK(a.hidden == b.hidden);
	CHECK(a.num_graphs == b.num_graphs);
}

inline void check_same(const std::vector<itgm::mining::MinedPattern>& a,
                       const std::vector<itgm::mining::MinedPattern>& b) {
	REQUIRE(a.size() == b.size());
	for (std::size_t i = 0; i < a.size(); ++i) {
		check_same(a[i], b[i]);
	}
}

inline void check_same(const itgm::mining::MiningResult& a,
                       const itgm::mining::MiningResult& b) {
	check_same(a.patterns, b.patterns);
	CHECK(a.uncompressed == b.uncompressed);
	CHECK(a.largest_size == b.largest_size);
	CHECK(a.complete == b.complete);
	CHECK(a.stopped == b.stopped);
	CHECK(a.sizes == b.sizes);
	REQUIRE(a.extension_graph.has_value() == b.extension_graph.has_value());
	if (a.extension_graph) {
		check_same(a.extension_graph->patterns, b.extension_graph->patterns);
		CHECK(a.extension_graph->links == b.extension_graph->links);
	}
}

} // namespace itgm_test

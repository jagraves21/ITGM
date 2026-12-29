// itgm/mining/detail/folder.hpp -- the files of a results folder, shared by saved.cpp
// and disk.cpp (not public API).
#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/errors.hpp"
#include "itgm/mining/binary.hpp"
#include "itgm/mining/saved.hpp"

namespace itgm::mining::detail {

inline const std::string data_file = "data.itgm";
inline const std::string initial_file = "initial.itgm";
inline const std::string labels_file = "data.labels";
inline const std::string search_file = "search.txt";
inline const std::string search_graphs_file = "search.itgm";
inline const std::string run_file = "run.txt";
inline const std::string checkpoint_file = "checkpoint.txt";
inline const std::string graphs_file = "patterns.itgm";
inline const std::string scores_file = "patterns.bin";
inline const std::string children_file = "children.bin";
inline const std::string parents_file = "parents.bin";
inline const std::string importance_file = "importance.bin";
inline const std::string support_file = "graphs.bin";
inline const std::string chosen_file = "chosen.instances.bin";
inline const std::string all_file = "all.instances.bin";

// Added to the names of files that are not complete, and of those that are to take the
// place of others.
inline const std::string part_suffix = ".part";
inline const std::string final_suffix = ".final";

inline const std::string running = "running";
inline const std::string stopped = "stopped";
inline const std::string finished = "finished";
inline const std::string finishing = "finishing";

bool is_there(const std::filesystem::path& path);
bool is_file(const std::filesystem::path& path);

// The kind of numbered files with the instances that a search one pattern at a time
// still needs. The other kinds are "size" and "chosen", numbered by size.
inline const std::string lists_kind = "lists";

// size-0001.instances.bin, or the same for another kind.
std::string size_file(int size, const std::string& kind = "size");
// The numbered instance files of a kind in a folder.
std::map<int, std::filesystem::path> size_files(const std::filesystem::path& folder,
                                                const std::string& kind = "size");

using Lines = std::vector<std::pair<std::string, std::string>>;

std::string format_text(const std::string& kind, const Lines& lines);
// The (key, value) lines of run.txt or checkpoint.txt.
Lines read_text(const std::filesystem::path& path, const std::string& kind);
Lines progress_lines(const Progress& progress, bool theoretical);
std::string run_text(std::uint64_t run, const Settings& settings,
                     const std::string& state, const std::string& reason = "",
                     const Progress* progress = nullptr);

// Throws MiningError for a folder that has something in it.
void check_new(const std::filesystem::path& folder);
void write_text(const std::filesystem::path& path, const std::string& text,
                const Write& write = plain_write);
// The text of data.itgm and, if there are any, of initial.itgm and data.labels.
Lines data_files(const Dataset& data, const Settings& settings);
// The run number, given those.
std::uint64_t run_number(const Settings& settings, const Lines& files);
// The first lines of patterns.itgm.
std::string graphs_head(const Graph& data);
// What comes after them for each graph: a comment, and the graph.
std::string graph_name(int id);
std::string graph_text(const Graph& graph);
// Adds what goes to patterns.itgm, which is position bytes long, to blocks, and returns
// the record of the pattern.
PatternRecord add_block(const MinedPattern& pattern, std::uint64_t position,
                        std::string& blocks);
// Links sorted by parent, and by child.
std::vector<LinkRecord> forward_links(const std::vector<Link>& links);
std::vector<LinkRecord> backward_links(const std::vector<Link>& links);
std::vector<ImportanceRecord>
importance_records(const std::vector<const MinedPattern*>& patterns);

std::vector<SupportRecord>
support_records(const std::vector<const MinedPattern*>& patterns);

std::vector<const MinedPattern*> pointers(const std::vector<MinedPattern>& patterns);

// Writes the files of a finished run. suffix is added to their names, which are
// collected in names without it.
class ResultWriter {
public:
	using Load = std::function<InstanceListPtr(const MinedPattern&)>;
	using Patterns = std::vector<const MinedPattern*>;

	ResultWriter(std::filesystem::path folder,
	             const std::shared_ptr<const Joined>& data, std::uint64_t run,
	             ByteOrder order = machine_order(), Write write = plain_write,
	             std::string suffix = "");

	const RowPacker& packer() const {
		return packer_;
	}
	std::filesystem::path path(const std::string& name);
	InstanceWriter instance_file(const std::string& name);
	// The graphs and scores of patterns, sorted by ID, and with importance, theirs.
	void patterns(const Patterns& patterns, bool importance);
	void links(const std::vector<Link>& links);
	void lists(const std::string& name, const Patterns& patterns, const Load& load);
	// Every instance of patterns, by size or all together.
	void instances(const Patterns& patterns, const Load& load, bool combine);
	void chosen(const Patterns& patterns, const std::string& name = chosen_file);

	std::vector<std::string> names;

private:
	template <typename Record>
	void records(const std::string& name, FileKind kind,
	             const std::vector<Record>& records);

	std::filesystem::path folder_;
	std::shared_ptr<const Graph> data_;
	bool collection_;
	std::uint64_t run_;
	ByteOrder order_;
	Write write_;
	std::string suffix_;
	RowPacker packer_;
};

// Copies the lists of the wanted patterns in files to one file. If that fails, nothing
// is left of it, and out.names is as before.
void join(
    const std::vector<std::filesystem::path>& files, std::uint64_t run,
    ResultWriter& out, const std::string& name,
    const Wanted& wanted = [](std::uint64_t) { return true; });

// Treats a failed write like reaching the limit.
template <typename Action>
auto on_disk(Action&& action) {
	try {
		return action();
	} catch (const FileError& e) {
		throw DiskError(std::string("writing the results failed: ") + e.what());
	}
}

// Does what can be done, and leaves the rest.
template <typename Action>
void if_possible(Action&& action) {
	try {
		action();
	} catch (const FileError&) {
	}
}

// Whether new files are ready to replace the others.
bool is_settling(const std::filesystem::path& folder);
// Puts the final files in place and removes the rest, as the checkpoint says.
void settle(const std::filesystem::path& folder);

} // namespace itgm::mining::detail

// itgm/mining/saved.hpp -- results folders: writing one, and reading it again.
//
//     data.itgm, data.labels      the data graph, or the graphs of a collection, and
//                                 their label names
//     patterns.itgm               the graph of every saved pattern
//     patterns.bin                a record for each: its ID, where its graph is in
//                                 patterns.itgm and how long that is, the number of
//                                 instances, L(H), L(D | H), its size, and its flags: 1
//                                 if its chosen instances are proven best, plus 2 if a
//                                 filter hid it
//     chosen.instances.bin        the disjoint instances behind each score
//     size-0001.instances.bin ... every instance of each pattern, if asked for, by size
//     or all.instances.bin        or all together
//     children.bin, parents.bin   the extension graph, if asked for: pairs of parent
//                                 and child, sorted by parent in one file; pairs of
//                                 child and parent, sorted by child, in the other
//     importance.bin              if the search had an importance function: each
//                                 pattern's ID and what the function returned
//     graphs.bin                  for a collection: each pattern's ID and how many
//                                 graphs have an instance of it
//     run.txt                     the settings, how far the search got and why it ended
//
// The instance files number the vertices of a collection in one sequence, those of
// graph 0 first, and so the edges.
//
// binary.hpp describes the .bin files. While a run is going on, or when it stopped
// early, the folder also has a checkpoint.txt (see disk.hpp). A Run can read it then
// too: it has every pattern found so far, and nothing of the size that was not
// finished. A search that extends one pattern at a time has a search.txt and two other
// kinds of files instead (see spilling.hpp). The files are the same, byte for byte, as
// those of itgm.mining in Python, and each can read and resume the other's.
//
//     itgm::mining::Run run("results");
//     const auto best = run.top().front();
//     for (const auto& instance : run.chosen(best.id).instances()) { ... }
#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include "itgm/graphs/dataset.hpp"
#include "itgm/mining/binary.hpp"
#include "itgm/mining/joined.hpp"
#include "itgm/mining/result.hpp"
#include "itgm/mining/settings.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

// What a search was given. The data is viewed as the settings' graph type.
struct Origin {
	std::shared_ptr<const Joined> data;
	Settings settings;
	// The results folder, if it had one.
	std::optional<std::filesystem::path> folder;
};

// How far a search has come.
struct Progress {
	double uncompressed = 0;      // L(D), in bits
	std::vector<SizeCount> sizes; // the patterns of size 0, 1, 2, ...
	std::vector<int> top;         // the IDs of the best patterns, best first
};

// How far a run on disk that has not finished is, from checkpoint.txt.
struct SavedCheckpoint {
	std::uint64_t run = 0;
	std::string state;
	// The final files, while they take the place of those of the search. What follows
	// is not known then.
	std::vector<std::string> keep;
	Progress progress;
	int next_id = 0;
	// How many bytes of each growing file count.
	std::map<std::string, std::uint64_t> lengths;
	// The key of the smallest instance of each of the best patterns, by ID.
	std::map<int, std::vector<int>> smallest;
	// In a beam search, the patterns of the last size to extend.
	std::optional<std::set<int>> beam;
	// The automorphisms of the patterns of the last size that are known already.
	std::map<int, std::vector<Permutation>> generators;

	// The last size that was finished, or -1.
	int size() const {
		return static_cast<int>(progress.sizes.size()) - 1;
	}
	static SavedCheckpoint read(const std::filesystem::path& path);
};

// A results folder, open for reading.
//
// Opening it reads the data graph but no patterns or instances, which are read when
// they are asked for. The patterns come without their chosen instances. Every function
// throws MiningError for what the run did not save and FormatError for a damaged file.
class Run {
public:
	// Throws MiningError if the folder holds no saved run.
	explicit Run(const std::filesystem::path& folder);

	const std::filesystem::path& folder() const {
		return folder_;
	}
	// What the search was asked for.
	const Settings& settings() const {
		return settings_;
	}
	// The run number.
	std::uint64_t number() const {
		return number_;
	}
	// "running", "stopped" or "finished".
	const std::string& state() const {
		return state_;
	}
	// Why the search ended.
	const std::string& stopped() const {
		return stopped_;
	}
	// Whether the search did all that it was asked for.
	bool complete() const {
		return state_ == "finished";
	}
	// Whether the run can be resumed.
	bool unfinished() const;
	// Where a search one size at a time is, if it can be resumed.
	const std::optional<SavedCheckpoint>& checkpoint() const {
		return checkpoint_;
	}
	// The data graphs with their label names.
	const std::shared_ptr<const Dataset>& dataset() const {
		return joined_->dataset();
	}
	// The data graph. The graphs of a collection are side by side in it, with the
	// numbers that instances and chosen use.
	const Graph& data() const {
		return *joined_->graph();
	}
	const std::shared_ptr<const Joined>& joined() const {
		return joined_;
	}
	// Whether the data has several graphs.
	bool collection() const {
		return joined_->size() > 1;
	}
	// L(D), in bits.
	double uncompressed() const {
		return progress_.uncompressed;
	}
	// How many patterns and instances of size 0, 1, 2, ... were searched.
	const std::vector<SizeCount>& sizes() const {
		return progress_.sizes;
	}
	const Progress& progress() const {
		return progress_;
	}

	// The number of saved patterns.
	std::size_t size();
	// count saved patterns by ID, from the one in place first.
	std::vector<MinedPattern> patterns(std::size_t first, std::size_t count);
	std::vector<MinedPattern> patterns() {
		return patterns(0, size());
	}
	// The pattern with this ID.
	MinedPattern pattern(int id);
	// The best patterns, best first.
	std::vector<MinedPattern> top();

	// The disjoint instances behind the score of a pattern, with the numbers of data().
	// joined()->split gives those of each graph of a collection.
	InstanceList chosen(int id);
	// Every instance of a pattern, overlapping ones included. The search must have
	// saved them, with SaveInstances::all.
	InstanceList instances(int id);
	// pattern with its chosen instances, if the run saved them.
	MinedPattern with_instances(MinedPattern pattern);

	// The IDs of the patterns one step larger, and one step smaller.
	std::vector<int> children(int id);
	std::vector<int> parents(int id);
	// Every (parent, child) pair, sorted.
	std::vector<Link> links();

	// What mine() returned, except for MiningResult::instances.
	MiningResult result();

	// Writes a pattern to path with .itgm added, its label names to .labels and its
	// instances to .instances, for the other tools. The instances are every one or only
	// the chosen ones; by default, all that the run saved. Returns the files written.
	std::vector<std::filesystem::path>
	export_pattern(int id, const std::filesystem::path& path,
	               std::optional<bool> every = std::nullopt);

private:
	friend class FolderStore;
	friend std::vector<std::string> check_run(const std::filesystem::path& folder);

	RecordFile<PatternRecord>& scores();
	RecordFile<ImportanceRecord>& importances();
	RecordFile<SupportRecord>& supports();
	RecordFile<LinkRecord>& link_file(bool children);
	std::optional<std::uint64_t> length_of(const std::string& file) const;
	std::vector<int> linked(bool children, int id);
	MinedPattern pattern_of(const PatternRecord& record);
	std::optional<InstanceList> list(const std::filesystem::path& path,
	                                 const MinedPattern& pattern);
	InstanceFile& instance_file(const std::filesystem::path& path);
	std::vector<std::filesystem::path> instance_files();
	void close();

	std::filesystem::path folder_;
	Settings settings_;
	std::uint64_t number_ = 0;
	std::string state_;
	std::string stopped_;
	Progress progress_;
	std::optional<SavedCheckpoint> checkpoint_;
	std::shared_ptr<const Joined> joined_;
	std::string graphs_head_;
	// Opened when they are needed.
	std::unique_ptr<RowPacker> packer_;
	std::unique_ptr<itgm::detail::File> graphs_;
	std::unique_ptr<RecordFile<PatternRecord>> scores_;
	std::unique_ptr<RecordFile<ImportanceRecord>> importances_;
	std::unique_ptr<RecordFile<SupportRecord>> supports_;
	std::unique_ptr<RecordFile<LinkRecord>> children_;
	std::unique_ptr<RecordFile<LinkRecord>> parents_;
	std::map<std::filesystem::path, std::unique_ptr<InstanceFile>> instance_files_;
};

// Writes the result of a search in memory to a new folder, as if the search had run
// there. Throws MiningError if the folder is not empty or the result is in one already.
void save_result(const MiningResult& result, const std::filesystem::path& folder);

// Joins the instance files of a finished run into one, all.instances.bin. Returns
// whether there was anything to join. Throws MiningError if the disk has no room for
// it.
bool combine_run(const std::filesystem::path& folder);

// What is wrong with the files of a run: nothing if they are all there, belong together
// and match their checksums.
std::vector<std::string> check_run(const std::filesystem::path& folder);

} // namespace itgm::mining

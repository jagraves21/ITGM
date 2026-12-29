// itgm/mining/disk.hpp -- searching with a results folder: the store, its checkpoints
// and the disk limit.
//
// DiskStore keeps each size's instances in a file of its own, under a name ending in
// .part until it is complete. When a size is finished, it saves in this order:
//
// 1. It renames the instance file, and writes the chosen instances of the best patterns
//    of that size to another one. It adds the patterns, scores and links to the end of
//    their files, and waits until the disk has everything.
// 2. It replaces checkpoint.txt in one step. The checkpoint says which sizes are
//    finished, which patterns are the best, and how long each of the growing files is.
// 3. It deletes the instance file of the size before, unless its instances are wanted.
//
// So after a crash at any moment, the last checkpoint describes a finished size, and
// resume removes whatever came after it. The header of a file that still grows says
// that it has 0 records; until the run is finished, the checkpoint knows better.
//
// At the end, finish writes the final files beside the others, under names ending in
// .final. A last checkpoint lists them, and only then do they replace the files of the
// search. If that is interrupted, resuming completes it.
#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <vector>

#include "itgm/graphs/dataset.hpp"
#include "itgm/mining/binary.hpp"
#include "itgm/mining/saved.hpp"
#include "itgm/mining/settings.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

namespace detail {
class ResultWriter;
}

// Without a max_disk, a run uses at most half of the free space and at most
// default_limit, and leaves spare_space free.
inline constexpr std::uint64_t default_limit = 10'000'000'000;
inline constexpr std::uint64_t spare_space = 5'000'000'000;

// How many bytes a run may use. used is what it takes up already. Throws MiningError if
// the disk has too little space.
std::uint64_t disk_limit(const std::filesystem::path& folder,
                         std::optional<std::uint64_t> asked, std::uint64_t used = 0);

// Counts the bytes in a run's folder and keeps them within the limit.
class Disk {
public:
	explicit Disk(std::filesystem::path folder);

	std::uint64_t limit = 0;
	std::uint64_t used = 0;

	// Counts them again.
	void measure();
	// Throws DiskError instead of passing the limit.
	void write(itgm::detail::File& f, std::string_view data);

private:
	std::filesystem::path folder_;
	std::uint64_t unseen_;
};

// What the stores that use a results folder share. A Miner with a folder makes its own
// store; only it calls the functions, which throw DiskError when the disk is too small.
class FolderStore : public Store {
public:
	~FolderStore() override;

	const std::filesystem::path& folder() const {
		return folder_;
	}

protected:
	FolderStore(std::filesystem::path folder, const std::shared_ptr<const Joined>& data,
	            const Settings& settings, std::uint64_t run, ByteOrder order);

	// Writes the files with the data graph, and then others with first, to a new
	// folder.
	void create_files(const std::vector<std::pair<std::string, std::string>>& data,
	                  const std::function<void()>& first);
	// The byte order of a run's files, which are closed.
	static ByteOrder closed(Run& run);
	// Writes run.txt.
	void describe(const std::string& state, const std::string& reason = "",
	              const Progress* progress = nullptr);
	// Whether there is room for this many more bytes.
	bool room(std::uint64_t needed) const;
	// Writes run.txt to the final files, and the checkpoint with which settle puts them
	// all in place, now or when the run is resumed. Of the other files, it leaves those
	// with the data and those to keep.
	void replace_files(detail::ResultWriter& out, const std::string& state,
	                   const std::string& reason, const Progress& progress,
	                   std::vector<std::string> keep = {});
	// Removes files that are not complete, and those that were to replace others.
	void remove_temporary();
	std::function<void(itgm::detail::File&, std::string_view)> writer();

	std::filesystem::path folder_;
	Settings settings_;
	std::shared_ptr<const Joined> joined_;
	std::shared_ptr<const Graph> data_; // the joined graph
	std::uint64_t run_;
	ByteOrder order_;
	Disk disk_;
	std::unique_ptr<detail::ResultWriter> result_;
};

// Keeps the instance lists, and everything else that a search of one size after another
// needs to go on later, in a results folder.
class DiskStore : public FolderStore {
public:
	// Starts a run in a new folder. The settings must have the data's graph type.
	static std::shared_ptr<DiskStore> create(const std::filesystem::path& folder,
	                                         const std::shared_ptr<const Joined>& data,
	                                         const Settings& settings);
	// Goes on with a stopped run in its folder. settings are its settings, with the
	// limits to use from now on.
	static std::shared_ptr<DiskStore> resume(Run& run, const Settings& settings);
	~DiskStore() override;

	void start(int size) override;
	void save(int id, const std::shared_ptr<const Graph>& pattern,
	          const InstanceListPtr& instances) override;
	InstanceListPtr load(int id, const std::shared_ptr<const Graph>& pattern) override;
	void commit(const Level& level) override;
	void abandon() override;

	// Whether there is room for this many more instance numbers.
	bool fits(std::uint64_t numbers) const;
	// Leaves a run that can be resumed.
	void stop(const std::string& reason, const Progress& progress);
	// Turns the files of the search into those of a finished run, which keeps patterns,
	// sorted by ID. Returns what went wrong without spoiling the run.
	std::vector<std::string> finish(const std::string& reason, const Progress& progress,
	                                const std::vector<MinedPattern>& patterns,
	                                const std::vector<Link>* links);
	// Closes the files.
	void close();

private:
	DiskStore(std::filesystem::path folder, const std::shared_ptr<const Joined>& data,
	          const Settings& settings, std::uint64_t run, ByteOrder order);

	void create_first();
	std::map<std::string, std::uint64_t> append(const Level& level);
	void write_checkpoint(const Level& level, bool theoretical,
	                      const std::map<std::string, std::uint64_t>& lengths);
	void clean_up(int size, const std::set<int>& wanted);
	void undo();
	std::vector<std::string> final_instances(detail::ResultWriter& out,
	                                         const std::vector<MinedPattern>& patterns,
	                                         std::vector<std::string>& warnings);

	std::unique_ptr<InstanceFile> last_;  // the instances of the last finished size
	std::unique_ptr<InstanceWriter> new_; // those of the size being built
	int size_ = -1;
	std::vector<std::string> growing_;
	std::map<std::string, std::uint64_t> lengths_;
};

// A run that can go on, or nothing after completing one that was only writing its
// results. Throws MiningError for a folder without either.
std::optional<Run> open_stopped(const std::filesystem::path& folder);

} // namespace itgm::mining

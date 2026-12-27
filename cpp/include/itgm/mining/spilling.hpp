// itgm/mining/spilling.hpp -- searching one pattern at a time with a results folder.
//
// A search that extends one pattern at a time can need any instance list next, but most
// of the time it needs one that it found a short time ago, and most lists are never
// needed again. So SpillingStore keeps new lists in memory. When they take up too much,
// it writes the oldest to a file of their own, lists-0001 and so on.
//
// Every few minutes, and when the search ends, save_state brings the folder up to date.
// The folder then looks as if the search had just been stopped and its result saved,
// plus two files that say how to go on (see state.hpp) and the instances of all
// patterns that are still needed. The new files replace the old ones all at once, so
// after a crash at any moment, the folder holds the search as it was the last time.
#pragma once

#include <chrono>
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

#include "itgm/mining/disk.hpp"
#include "itgm/mining/state.hpp"

namespace itgm::mining {

class SpillingStore : public FolderStore {
public:
	using Clock = std::chrono::steady_clock;

	// Starts a run in a new folder. The settings must have the data's graph type.
	static std::shared_ptr<SpillingStore>
	create(const std::filesystem::path& folder,
	       const std::shared_ptr<const Dataset>& data, const Settings& settings);
	// Goes on with a stopped run in its folder. settings are its settings, with the
	// limits to use from now on.
	static std::pair<std::shared_ptr<SpillingStore>, SearchState>
	resume(Run& run, const Settings& settings);
	~SpillingStore() override;

	void start(int /*size*/) override {}
	void save(int id, const std::shared_ptr<const Graph>& pattern,
	          const InstanceListPtr& instances) override;
	InstanceListPtr load(int id, const std::shared_ptr<const Graph>& pattern) override;
	void discard(int id) override;
	bool saves_state() const override {
		return true;
	}

	// Whether bringing the folder up to date makes much room.
	bool garbage() const;
	// Whether it is time to bring the folder up to date, or worth it because the room
	// is getting less.
	bool due() const;
	// Whether there is room for this many more instance numbers, and to bring the
	// folder up to date with `found` patterns.
	bool fits(std::uint64_t numbers, std::uint64_t found) const;

	// Brings the folder up to date. patterns are those of the result, by ID, and links
	// the steps between them if the extension graph is wanted. With a reason, the
	// search ends here for now. began is when the work for this began.
	void save_state(Clock::time_point began, const SearchState& state,
	                const Progress& progress, const std::vector<MinedPattern>& patterns,
	                const std::vector<Link>* links,
	                const std::optional<std::string>& reason = std::nullopt);
	// Turns the folder into that of a finished run, which keeps patterns, by ID.
	void finish(const std::string& reason, const Progress& progress,
	            const std::vector<MinedPattern>& patterns,
	            const std::vector<Link>* links);
	// Leaves a run that can be resumed from the last time the folder was brought up to
	// date.
	void stop(const std::string& reason);
	// Closes the files.
	void close();

private:
	// Where a list is on the disk.
	struct Place {
		InstanceFile* file;
		ListRecord record;

		std::uint64_t bytes() const {
			return record.count * record.per_instance *
			       static_cast<std::uint64_t>(file->width());
		}
	};
	struct Held {
		std::shared_ptr<const Graph> pattern;
		InstanceListPtr instances;
	};

	SpillingStore(std::filesystem::path folder,
	              const std::shared_ptr<const Dataset>& data, const Settings& settings,
	              std::uint64_t run, ByteOrder order);

	void forget(int id);
	void spill(std::size_t most);
	void write_lists(const std::vector<int>& ids);
	void settle_again();
	void write_unsaved();
	void open(const std::filesystem::path& path, const std::set<int>& wanted);
	void tidy();
	std::set<const InstanceFile*> used() const;
	std::uint64_t bytes_needed() const;
	std::uint64_t bytes_in_files() const;
	void save_files(const SearchState& state, const Progress& progress,
	                const std::vector<MinedPattern>& patterns,
	                const std::vector<Link>* links, const std::string& told,
	                const std::string& reason);
	void write_final(const std::function<void(detail::ResultWriter&)>& write);
	void write_result(detail::ResultWriter& out,
	                  const std::vector<MinedPattern>& patterns,
	                  const std::vector<Link>* links);

	std::map<int, Held> memory_;  // the lists in memory; the first are the oldest
	std::size_t held_ = 0;        // how many numbers they have
	std::size_t unsaved_ = 0;     // how many of those are not on the disk
	std::map<int, Place> places_; // the lists on the disk that are still needed
	std::vector<std::unique_ptr<InstanceFile>> files_;
	int next_file_ = 1;
	std::uint64_t results_ = 0;   // how many bytes the folder's other files have
	std::uint64_t num_saved_ = 0; // how many patterns those have
	// How many bytes were not needed when the folder was last brought up to date, but
	// are in files with others that were.
	std::uint64_t stuck_ = 0;
	Clock::time_point saved_ = Clock::now();
	std::chrono::duration<double> took_{0};
};

// How to go on with a stopped run, and the names of the files with instances.
std::pair<SearchState, std::vector<std::string>> read_state(Run& run);

namespace detail {

// Lets the tests use small numbers.
struct SpillingLimits {
	std::size_t memory = 50'000'000; // how many instance numbers to keep in memory
	// The folder is brought up to date after `interval` seconds, or if that takes long,
	// after `share` times as long as it took the last time.
	double interval = 300;
	double share = 20;
	std::size_t most_files = 50; // with lists, before they are joined
};
SpillingLimits& spilling_limits();

} // namespace detail

} // namespace itgm::mining

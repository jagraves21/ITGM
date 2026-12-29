#include "itgm/mining/spilling.hpp"

#include <algorithm>

#include "itgm/detail/checksums.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/native.hpp"
#include "itgm/mining/detail/folder.hpp"
#include "itgm/mining/detail/state.hpp"

namespace itgm::mining {

namespace fs = std::filesystem;
namespace files = itgm::detail;
using namespace detail;

namespace {

// About how many bytes the files other than those with lists take, and how many more
// for each pattern at least.
constexpr std::uint64_t overhead = 2000;
constexpr std::uint64_t per_pattern = 300;

const std::string checksum_key = "checksum ";

} // namespace

SpillingLimits& detail::spilling_limits() {
	static SpillingLimits limits;
	return limits;
}

// -- starting -----------------------------------------------------------------------

SpillingStore::SpillingStore(fs::path folder, const std::shared_ptr<const Joined>& data,
                             const Settings& settings, std::uint64_t run,
                             ByteOrder order)
    : FolderStore(std::move(folder), data, settings, run, order) {}

SpillingStore::~SpillingStore() = default;

std::shared_ptr<SpillingStore>
SpillingStore::create(const fs::path& given, const std::shared_ptr<const Joined>& data,
                      const Settings& settings) {
	const fs::path folder = files::plain_path(given);
	check_new(folder);
	const auto texts = data_files(*data->dataset(), settings);
	const std::uint64_t run = run_number(settings, texts);
	std::shared_ptr<SpillingStore> store(
	    new SpillingStore(folder, data, settings, run, machine_order()));
	store->create_files(texts, [&] {
		store->describe(running);
		const std::vector<Link> no_links;
		store->save_files({}, {}, {}, settings.extension_graph ? &no_links : nullptr,
		                  running, "");
	});
	return store;
}

std::pair<std::shared_ptr<SpillingStore>, SearchState>
SpillingStore::resume(Run& run, const Settings& settings) {
	auto saved = read_state(run);
	SearchState& state = saved.first;
	const std::vector<std::string>& names = saved.second;
	const fs::path& folder = run.folder();
	const ByteOrder order = closed(run);
	std::shared_ptr<SpillingStore> store(
	    new SpillingStore(folder, run.joined(), settings, run.number(), order));
	const auto there = size_files(folder, lists_kind);
	if (!there.empty()) {
		store->next_file_ = there.rbegin()->first + 1;
	}
	std::set<int> needed;
	for (const Known& x : state.waiting) {
		needed.insert(x.id);
	}
	if (settings.save_instances == SaveInstances::all) {
		for (const MinedPattern& p : state.patterns) {
			needed.insert(p.id);
		}
		for (const auto& shortlist : state.best) {
			for (const auto& x : shortlist) {
				needed.insert(x.first.id);
			}
		}
	}
	on_disk([&] {
		store->remove_temporary();
		for (const auto& item : there) {
			const std::string name = item.second.filename().string();
			if (std::find(names.begin(), names.end(), name) == names.end()) {
				files::remove_file(item.second);
			}
		}
		for (const std::string& name : names) {
			if (is_file(folder / name)) {
				store->open(folder / name, needed);
			}
		}
		store->disk_.measure();
		store->results_ = store->disk_.used - store->bytes_in_files();
		store->num_saved_ = state.found.size();
		store->describe(running, "", &run.progress());
	});
	for (int id : needed) {
		if (store->places_.count(id) == 0) {
			throw FormatError((folder / search_file).string() +
			                  " is damaged: no file has the instances of pattern " +
			                  std::to_string(id));
		}
	}
	return {std::move(store), std::move(state)};
}

std::pair<SearchState, std::vector<std::string>> read_state(Run& run) {
	const fs::path path = run.folder() / search_file;
	const fs::path graphs = run.folder() / search_graphs_file;
	const Lines lines = read_text(path, "search");
	const Values values(path, lines);
	const std::string text = files::read_file(path);
	const std::size_t end = text.rfind(checksum_key);
	const std::uint32_t checksum = files::crc32(std::string_view(text).substr(0, end),
	                                            files::crc32(files::read_file(graphs)));
	if (end == std::string::npos ||
	    values.number(values.text("checksum"), 16) != checksum) {
		throw FormatError(path.string() + " or " + search_graphs_file +
		                  " is damaged: the checksum differs");
	}
	if (values.number(values.text("number"), 16) != run.number()) {
		throw FormatError(path.string() + " belongs to another run");
	}
	auto out = parse_state(
	    values, lines, [&] { return io::read_dataset(graphs.string()); },
	    run.progress(), run.collection());
	if (run.settings().extension_graph) {
		SearchState& state = out.first;
		for (const MinedPattern& p : run.patterns()) {
			state.patterns.push_back(run.with_instances(p));
		}
		for (const auto& shortlist : state.best) {
			for (const auto& x : shortlist) {
				state.patterns.at(static_cast<std::size_t>(x.first.id)) = x.first;
			}
		}
		state.links = run.links();
	}
	return out;
}

// -- the instances ------------------------------------------------------------------

void SpillingStore::save(int id, const std::shared_ptr<const Graph>& pattern,
                         const InstanceListPtr& instances) {
	memory_[id] = {pattern, instances};
	held_ += instances->numbers().size();
	unsaved_ += instances->numbers().size();
	if (held_ > spilling_limits().memory) {
		spill(spilling_limits().memory / 2);
	}
}

InstanceListPtr SpillingStore::load(int id,
                                    const std::shared_ptr<const Graph>& pattern) {
	const auto held = memory_.find(id);
	if (held != memory_.end()) {
		return held->second.instances;
	}
	const auto place = places_.find(id);
	if (place == places_.end()) {
		throw MiningError(folder_.string() + " has no instances of pattern " +
		                  std::to_string(id));
	}
	const auto& [file, record] = place->second;
	return std::make_shared<const InstanceList>(result_->packer().unpack(
	    *pattern, static_cast<int>(record.per_instance), file->numbers(record)));
}

void SpillingStore::discard(int id) {
	forget(id);
	places_.erase(id);
}

// Removes a list from memory.
void SpillingStore::forget(int id) {
	const auto held = memory_.find(id);
	if (held == memory_.end()) {
		return;
	}
	const std::size_t size = held->second.instances->numbers().size();
	held_ -= size;
	if (places_.count(id) == 0) {
		unsaved_ -= size;
	}
	memory_.erase(held);
}

// Removes the oldest lists from memory until it has at most this many numbers. Those
// that are not on the disk yet are written there.
void SpillingStore::spill(std::size_t most) {
	std::vector<int> out;
	std::vector<int> unsaved;
	std::size_t left = held_;
	for (const auto& [id, held] : memory_) {
		if (left <= most) {
			break;
		}
		out.push_back(id);
		left -= held.instances->numbers().size();
		if (places_.count(id) == 0) {
			unsaved.push_back(id);
		}
	}
	write_lists(unsaved);
	for (int id : out) {
		forget(id);
	}
}

// Writes the lists that are only in memory.
void SpillingStore::write_unsaved() {
	std::vector<int> ids;
	for (const auto& item : memory_) {
		if (places_.count(item.first) == 0) {
			ids.push_back(item.first);
		}
	}
	write_lists(ids);
}

// Writes these lists, which are sorted and in memory or on the disk, to a new file.
void SpillingStore::write_lists(const std::vector<int>& ids) {
	if (ids.empty()) {
		return;
	}
	const std::string name = size_file(next_file_, lists_kind);
	const fs::path path = folder_ / name;
	on_disk([&] {
		settle_again();
		try {
			// The file is closed before it is removed, as Windows wants.
			InstanceWriter dest = result_->instance_file(name + part_suffix);
			for (int id : ids) {
				const auto number = static_cast<std::uint64_t>(id);
				const auto held = memory_.find(id);
				if (held != memory_.end()) {
					const auto [per_instance, numbers] = result_->packer().pack(
					    *held->second.pattern, *held->second.instances);
					dest.add(number, per_instance, numbers);
				} else {
					const auto& [file, record] = places_.at(id);
					dest.add(number, static_cast<int>(record.per_instance),
					         file->numbers(record));
				}
			}
			dest.close();
			files::replace_file(dest.path(), path);
		} catch (...) {
			if_possible([&] {
				remove_temporary();
				disk_.measure();
			});
			throw;
		}
		++next_file_;
		open(path, {ids.begin(), ids.end()});
	});
}

void SpillingStore::open(const fs::path& path, const std::set<int>& wanted) {
	files_.push_back(std::make_unique<InstanceFile>(path, run_));
	InstanceFile& file = *files_.back();
	for (const ListRecord& record : file.records()) {
		const int id = static_cast<int>(record.id);
		if (wanted.count(id) == 0) {
			continue;
		}
		const auto held = memory_.find(id);
		if (held != memory_.end() && places_.count(id) == 0) {
			unsaved_ -= held->second.instances->numbers().size();
		}
		places_[id] = {&file, record};
	}
}

// Copies the lists that are needed to one file if the files hold many others, or if
// there are many files. Without room for that, they stay as they are.
void SpillingStore::tidy() {
	if (2 * bytes_needed() >= bytes_in_files() &&
	    used().size() <= spilling_limits().most_files) {
		return;
	}
	std::vector<int> ids;
	for (const auto& item : places_) {
		ids.push_back(item.first);
	}
	try {
		write_lists(ids);
	} catch (const DiskError&) {
	}
}

// The files that have a list that is still needed.
std::set<const InstanceFile*> SpillingStore::used() const {
	std::set<const InstanceFile*> out;
	for (const auto& item : places_) {
		out.insert(item.second.file);
	}
	return out;
}

std::uint64_t SpillingStore::bytes_needed() const {
	std::uint64_t out = 0;
	for (const auto& item : places_) {
		out += item.second.bytes();
	}
	return out;
}

std::uint64_t SpillingStore::bytes_in_files() const {
	std::uint64_t out = 0;
	for (const auto& file : files_) {
		out += file->first();
	}
	return out;
}

bool SpillingStore::garbage() const {
	return bytes_in_files() - bytes_needed() > stuck_ + disk_.limit / 20;
}

// -- the folder ---------------------------------------------------------------------

bool SpillingStore::due() const {
	if (disk_.used > disk_.limit / 2 && garbage()) {
		return true;
	}
	const std::chrono::duration<double> since = Clock::now() - saved_;
	return since.count() >= std::max(spilling_limits().interval,
	                                 spilling_limits().share * took_.count());
}

bool SpillingStore::fits(std::uint64_t numbers, std::uint64_t found) const {
	const std::uint64_t each =
	    std::max(per_pattern, results_ / std::max(num_saved_, std::uint64_t{10}));
	const std::uint64_t results = overhead + each * found * 3 / 2; // and some more
	return room((numbers + unsaved_) *
	                static_cast<std::uint64_t>(number_width(*data_)) +
	            results);
}

void SpillingStore::save_state(Clock::time_point began, const SearchState& state,
                               const Progress& progress,
                               const std::vector<MinedPattern>& patterns,
                               const std::vector<Link>* links,
                               const std::optional<std::string>& reason) {
	write_unsaved();
	tidy();
	save_files(state, progress, patterns, links, reason ? stopped : running,
	           reason.value_or(""));
	stuck_ = bytes_in_files() - bytes_needed();
	saved_ = Clock::now();
	took_ = saved_ - began;
}

void SpillingStore::save_files(const SearchState& state, const Progress& progress,
                               const std::vector<MinedPattern>& patterns,
                               const std::vector<Link>* links, const std::string& told,
                               const std::string& reason) {
	const auto needed = used();
	std::vector<std::string> lists;
	for (const auto& file : files_) {
		if (needed.count(file.get()) != 0) {
			lists.push_back(file->path().filename().string());
		}
	}
	write_final([&](ResultWriter& out) {
		const std::uint64_t before = disk_.used;
		write_result(out, patterns, links);
		out.chosen(pointers(patterns));
		std::uint32_t checksum = 0;
		{
			files::File f(out.path(search_graphs_file), files::File::Open::create);
			const auto add = [&](const std::string& text) {
				disk_.write(f, text);
				checksum = files::crc32(text, checksum);
			};
			add(graphs_head(*data_));
			for (const auto& [id, graph] : state.graphs()) {
				add(graph_name(id) + graph_text(*graph));
			}
			f.sync();
			f.close();
		}
		Lines lines = {{"number", files::hex(run_)}};
		for (auto& line :
		     state_lines(state, lists, settings_.theoretical, joined_->size() > 1)) {
			lines.push_back(std::move(line));
		}
		std::string text = format_text("search", lines);
		text +=
		    checksum_key + files::hex(files::crc32(text, checksum)).substr(8) + "\n";
		write_text(out.path(search_file), text, writer());
		replace_files(out, told, reason, progress, lists);
		results_ = disk_.used - before;
		num_saved_ = state.found.size();
	});
	files_.erase(
	    std::remove_if(files_.begin(), files_.end(),
		               [&](const auto& file) { return needed.count(file.get()) == 0; }),
	    files_.end());
	on_disk([&] {
		settle(folder_);
		disk_.measure();
	});
}

void SpillingStore::finish(const std::string& reason, const Progress& progress,
                           const std::vector<MinedPattern>& patterns,
                           const std::vector<Link>* links) {
	write_final([&](ResultWriter& out) {
		write_result(out, patterns, links);
		if (settings_.save_instances != SaveInstances::none) {
			out.chosen(pointers(patterns));
		}
		if (settings_.save_instances == SaveInstances::all) {
			out.instances(
			    pointers(patterns),
			    [&](const MinedPattern& p) { return load(p.id, p.graph); },
			    settings_.combine);
		}
		replace_files(out, finished, reason, progress);
	});
	close();
	on_disk([&] { settle(folder_); });
}

// Puts new files in place if that failed before. It must come before writing others,
// because it removes files that the new ones do not name.
void SpillingStore::settle_again() {
	if (is_settling(folder_)) {
		settle(folder_);
	}
}

// Writes new files beside the others, or nothing if that fails.
void SpillingStore::write_final(const std::function<void(ResultWriter&)>& write) {
	try {
		on_disk([&] {
			settle_again();
			disk_.measure();
			ResultWriter out(folder_, joined_, run_, order_, writer(), final_suffix);
			write(out);
		});
	} catch (...) {
		if_possible([&] {
			if (!is_settling(folder_)) {
				remove_temporary();
				disk_.measure();
			}
		});
		throw;
	}
}

void SpillingStore::write_result(ResultWriter& out,
                                 const std::vector<MinedPattern>& patterns,
                                 const std::vector<Link>* links) {
	out.patterns(pointers(patterns), settings_.importance);
	if (links != nullptr) {
		out.links(*links);
	}
}

void SpillingStore::stop(const std::string& reason) {
	try {
		const Progress progress = Run(folder_).progress();
		describe(stopped, reason, &progress);
	} catch (const Error&) { // it can be resumed without knowing why it stopped
	}
	close();
}

void SpillingStore::close() {
	files_.clear();
	places_.clear();
}

} // namespace itgm::mining

#include "itgm/mining/disk.hpp"

#include <algorithm>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/mining/detail/folder.hpp"

namespace itgm::mining {

namespace fs = std::filesystem;
namespace files = itgm::detail;
using namespace detail;

namespace {

// How many bytes to write before looking at the free space again.
constexpr std::uint64_t look_again = 64'000'000;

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

bool is_there(const fs::path& path) {
	std::error_code error;
	return fs::exists(path, error);
}

bool ends_with(const std::string& text, const std::string& end) {
	return text.size() >= end.size() &&
	       text.compare(text.size() - end.size(), end.size(), end) == 0;
}

bool is_temporary(const fs::path& path) {
	const std::string name = path.filename().string();
	return ends_with(name, part_suffix) || ends_with(name, final_suffix);
}

fs::path part_of(const fs::path& path) {
	fs::path out = path;
	out += part_suffix;
	return out;
}

// Replaces a file in one step.
void replace_text(const fs::path& path, const std::string& text) {
	write_text(part_of(path), text);
	files::replace_file(part_of(path), path);
	files::sync_folder(path.parent_path());
}

std::string state_of(const fs::path& checkpoint) {
	std::string state;
	for (const auto& [key, value] : read_text(checkpoint, "checkpoint")) {
		if (key == "state") {
			state = value;
		}
	}
	return state;
}

// The files that a run made, other than the checkpoint.
std::vector<fs::path> own_files(const fs::path& folder) {
	std::set<std::string> fixed = {graphs_file, scores_file, importance_file,
	                               children_file, parents_file};
	for (const char* kind : {"size", "chosen"}) {
		for (const auto& item : size_files(folder, kind)) {
			fixed.insert(item.second.filename().string());
		}
	}
	std::vector<fs::path> out;
	for (const fs::path& path : files::list_folder(folder)) {
		if (fixed.count(path.filename().string()) != 0 || is_temporary(path)) {
			out.push_back(path);
		}
	}
	return out;
}

// Puts the final files in place and removes the rest, as the checkpoint says.
void settle(const fs::path& folder) {
	const auto keep = SavedCheckpoint::read(folder / checkpoint_file).keep;
	for (const std::string& name : keep) {
		if (is_there(folder / (name + final_suffix))) {
			files::replace_file(folder / (name + final_suffix), folder / name);
		}
	}
	for (const fs::path& path : own_files(folder)) {
		if (std::find(keep.begin(), keep.end(), path.filename().string()) ==
		    keep.end()) {
			files::remove_file(path);
		}
	}
	files::sync_folder(folder);
	files::remove_file(folder / checkpoint_file);
	files::sync_folder(folder);
}

} // namespace

// -- the limit ----------------------------------------------------------------------

std::uint64_t disk_limit(const fs::path& folder, std::optional<std::uint64_t> asked,
                         std::uint64_t used) {
	fs::path place = files::plain_path(folder);
	while (!is_there(place) && place.has_relative_path()) {
		place = place.has_parent_path() ? place.parent_path() : fs::path(".");
	}
	const std::uint64_t free = files::free_space(place) + used;
	if (asked) {
		if (*asked > free) {
			throw MiningError("max_disk is " + files::with_commas(*asked) +
			                  " bytes, but only " + files::with_commas(free) +
			                  " are free");
		}
		return *asked;
	}
	if (free <= spare_space) {
		throw MiningError("only " + files::with_commas(free) +
		                  " bytes are free on the disk; set max_disk to say how many "
		                  "the search may use");
	}
	return std::min({free / 2, default_limit, free - spare_space});
}

Disk::Disk(fs::path folder) : folder_(std::move(folder)), unseen_(look_again) {
	measure();
}

void Disk::measure() {
	if (!is_there(folder_)) {
		return;
	}
	used = 0;
	for (const fs::path& path : files::list_folder(folder_)) {
		used += files::size_of_file(path);
	}
}

void Disk::write(files::File& f, std::string_view data) {
	if (used + data.size() > limit) {
		throw DiskError("the run reached its disk limit of " +
		                files::with_commas(limit) + " bytes");
	}
	unseen_ += data.size();
	if (unseen_ >= look_again) {
		unseen_ = 0;
		if (files::free_space(folder_) < data.size()) {
			throw DiskError("the disk is full");
		}
	}
	f.write(data);
	used += data.size();
}

// -- starting -----------------------------------------------------------------------

DiskStore::DiskStore(fs::path folder, const std::shared_ptr<const Dataset>& data,
                     const Settings& settings, std::uint64_t run, ByteOrder order)
    : folder_(std::move(folder)), settings_(settings), data_(data, &(*data)[0]),
      run_(run), order_(order), disk_(folder_),
      result_(std::make_unique<ResultWriter>(
          folder_, data_, run_, order_,
          [this](files::File& f, std::string_view bytes) { disk_.write(f, bytes); })),
      growing_({graphs_file, scores_file}) {
	if (settings.extension_graph) {
		growing_.push_back(children_file);
		growing_.push_back(parents_file);
	}
	if (settings.importance) {
		growing_.push_back(importance_file);
	}
}

DiskStore::~DiskStore() = default;

std::shared_ptr<DiskStore> DiskStore::create(const fs::path& given,
                                             const std::shared_ptr<const Dataset>& data,
                                             const Settings& settings) {
	const fs::path folder = files::plain_path(given);
	check_new(folder);
	const auto texts = data_files(*data);
	const std::uint64_t run = settings.run_number(texts[0].second);
	std::shared_ptr<DiskStore> store(
	    new DiskStore(folder, data, settings, run, machine_order()));
	store->disk_.limit = disk_limit(folder, settings.max_disk);
	try {
		on_disk([&] { store->create_files(texts); });
	} catch (...) {
		if_possible([&] { // the folder was empty before
			for (const fs::path& path : files::list_folder(folder)) {
				files::remove_file(path);
			}
		});
		throw;
	}
	return store;
}

void DiskStore::create_files(const Lines& texts) {
	const auto write = [this](files::File& f, std::string_view data) {
		disk_.write(f, data);
	};
	files::make_folder(folder_);
	for (const auto& [name, text] : texts) {
		write_text(folder_ / name, text, write);
	}
	write_text(folder_ / graphs_file, graphs_head(*data_), write);
	const std::pair<std::string, FileKind> kinds[] = {
	    {scores_file, FileKind::patterns},
	    {children_file, FileKind::children},
	    {parents_file, FileKind::parents},
	    {importance_file, FileKind::importances}};
	for (const auto& [name, kind] : kinds) {
		if (std::find(growing_.begin(), growing_.end(), name) != growing_.end()) {
			write_text(folder_ / name, file_header(kind, run_, order_), write);
		}
	}
	for (const std::string& name : growing_) {
		lengths_[name] = files::size_of_file(folder_ / name);
	}
	describe(running);
	const std::vector<MinedPattern> no_patterns;
	const std::vector<Link> no_links;
	const std::vector<SizeCount> no_sizes;
	write_checkpoint({-1, no_patterns, no_links, {}, 0, 0, no_sizes, {}}, false,
	                 lengths_);
}

std::shared_ptr<DiskStore> DiskStore::resume(Run& run, const Settings& settings) {
	const fs::path& folder = run.folder();
	const ByteOrder order = run.scores().order();
	run.close();
	std::shared_ptr<DiskStore> store(
	    new DiskStore(folder, run.dataset(), settings, run.number(), order));
	store->disk_.limit = disk_limit(folder, settings.max_disk, store->disk_.used);
	on_disk([&] {
		store->undo();
		for (const auto& [size, path] : size_files(folder)) {
			if (size < store->size_ && settings.save_instances != SaveInstances::all) {
				files::remove_file(path);
			}
		}
		store->disk_.measure();
		store->describe(running);
	});
	if (store->size_ >= 0) {
		store->last_ = std::make_unique<InstanceFile>(folder / size_file(store->size_),
		                                              run.number());
	}
	return store;
}

// Writes run.txt.
void DiskStore::describe(const std::string& state, const std::string& reason,
                         const Progress* progress) {
	replace_text(folder_ / run_file,
	             run_text(run_, settings_, state, reason, progress));
}

// -- the instances ------------------------------------------------------------------

void DiskStore::start(int size) {
	if (size != size_ + 1) {
		throw MiningError("the search was interrupted; resume it from its folder");
	}
	on_disk([&] {
		new_ = std::make_unique<InstanceWriter>(
		    part_of(folder_ / size_file(size)), run_, number_width(*data_), order_,
		    [this](files::File& f, std::string_view data) { disk_.write(f, data); });
	});
}

void DiskStore::save(int id, const std::shared_ptr<const Graph>& pattern,
                     const InstanceListPtr& instances) {
	on_disk([&] {
		const auto [per_instance, numbers] =
		    result_->packer().pack(*pattern, *instances);
		new_->add(static_cast<std::uint64_t>(id), per_instance, numbers);
	});
}

InstanceListPtr DiskStore::load(int id, const std::shared_ptr<const Graph>& pattern) {
	const auto number = static_cast<std::uint64_t>(id);
	int per_instance = 0;
	std::vector<int> numbers;
	if (new_ && new_->has(number)) {
		std::tie(per_instance, numbers) = new_->load(number);
	} else {
		const auto record = last_ ? last_->find(number) : std::nullopt;
		if (!record) {
			throw MiningError(folder_.string() + " has no instances of pattern " +
			                  std::to_string(id));
		}
		per_instance = static_cast<int>(record->per_instance);
		numbers = last_->numbers(*record);
	}
	return std::make_shared<const InstanceList>(
	    result_->packer().unpack(*pattern, per_instance, std::move(numbers)));
}

bool DiskStore::fits(std::uint64_t numbers) const {
	const std::uint64_t left = disk_.limit - std::min(disk_.limit, disk_.used);
	return numbers <= std::min(left, files::free_space(folder_)) /
	                      static_cast<std::uint64_t>(number_width(*data_));
}

// -- finishing a size ---------------------------------------------------------------

void DiskStore::commit(const Level& level) {
	std::set<int> wanted;
	for (const auto& item : level.top) {
		wanted.insert(item.first);
	}
	ResultWriter::Patterns kept;
	for (const MinedPattern& p : level.patterns) {
		if (settings_.extension_graph) {
			wanted.insert(p.id);
		}
		if (wanted.count(p.id) != 0) {
			kept.push_back(&p);
		}
	}
	const fs::path path = folder_ / size_file(level.size);
	lengths_ = on_disk([&] {
		const auto done = std::move(new_);
		done->close();
		files::replace_file(done->path(), path);
		const std::string chosen = size_file(level.size, "chosen");
		result_->chosen(kept, chosen + part_suffix);
		files::replace_file(folder_ / (chosen + part_suffix), folder_ / chosen);
		auto lengths = append(level);
		files::sync_folder(folder_);
		write_checkpoint(level, settings_.theoretical, lengths);
		return lengths;
	});
	size_ = level.size;
	last_ = std::make_unique<InstanceFile>(path, run_);
	clean_up(level.size - 1, wanted);
	disk_.measure();
}

// Adds a size to the growing files. Returns their new lengths.
std::map<std::string, std::uint64_t> DiskStore::append(const Level& level) {
	std::map<std::string, std::string> added;
	std::string& blocks = added[graphs_file];
	std::vector<PatternRecord> scores;
	const std::uint64_t start = lengths_.at(graphs_file);
	for (const MinedPattern& p : level.patterns) {
		scores.push_back(add_block(p, start + blocks.size(), blocks));
	}
	added[scores_file] = pack_records(scores, order_);
	if (settings_.extension_graph) {
		added[children_file] = pack_records(forward_links(level.links), order_);
		added[parents_file] = pack_records(backward_links(level.links), order_);
	}
	if (settings_.importance) {
		added[importance_file] =
		    pack_records(importance_records(pointers(level.patterns)), order_);
	}
	std::map<std::string, std::uint64_t> lengths;
	for (const std::string& name : growing_) {
		const std::string& data = added.at(name);
		files::File f(folder_ / name, files::File::Open::append);
		disk_.write(f, data);
		f.sync();
		f.close();
		lengths[name] = lengths_.at(name) + data.size();
	}
	return lengths;
}

void DiskStore::write_checkpoint(const Level& level, bool theoretical,
                                 const std::map<std::string, std::uint64_t>& lengths) {
	Progress progress{level.uncompressed, level.sizes, {}};
	for (const auto& item : level.top) {
		progress.top.push_back(item.first);
	}
	Lines lines = {{"number", files::hex(run_)}, {"state", running}};
	for (auto& item : progress_lines(progress, theoretical)) {
		lines.push_back(std::move(item));
	}
	lines.emplace_back("next", std::to_string(level.next_id));
	for (const std::string& name : growing_) {
		lines.emplace_back("length", name + " " + std::to_string(lengths.at(name)));
	}
	if (level.beam) {
		lines.emplace_back("beam", files::join_ints(*level.beam, " "));
	}
	for (const auto& [id, smallest] : level.top) {
		lines.emplace_back("smallest",
		                   std::to_string(id) + " " + files::join_ints(*smallest, " "));
	}
	for (const auto& [id, generators] : level.generators) {
		std::string text = std::to_string(id);
		for (const Permutation& a : *generators) {
			text += " / " + files::join_ints(a, " ");
		}
		lines.emplace_back("automorphisms", text);
	}
	replace_text(folder_ / checkpoint_file, format_text("checkpoint", lines));
}

// Removes the instances of a size that has been extended, or keeps those of the wanted
// patterns. What cannot be removed now is removed at the end.
void DiskStore::clean_up(int size, const std::set<int>& wanted) {
	const std::string name = size_file(size);
	if (size < 0 || !is_there(folder_ / name)) {
		return;
	}
	const auto keep_wanted = [&] {
		join({folder_ / name}, run_, *result_, name + part_suffix,
		     [&](std::uint64_t id) { return wanted.count(static_cast<int>(id)) != 0; });
		files::replace_file(folder_ / (name + part_suffix), folder_ / name);
	};
	if_possible([&] {
		if (settings_.save_instances != SaveInstances::all) {
			files::remove_file(folder_ / name);
		} else if (!settings_.extension_graph) {
			try {
				keep_wanted();
			} catch (const DiskError&) {
			}
		}
	});
}

void DiskStore::abandon() {
	new_.reset();
	if_possible([&] {
		undo();
		disk_.measure();
	});
}

// Removes whatever came after the checkpoint in the folder, which may be newer than
// what this object knows if it was interrupted.
void DiskStore::undo() {
	const SavedCheckpoint checkpoint = SavedCheckpoint::read(folder_ / checkpoint_file);
	if (checkpoint.state == finishing) {
		return;
	}
	for (const std::string& name : growing_) {
		if (checkpoint.lengths.count(name) == 0) {
			throw FormatError((folder_ / checkpoint_file).string() +
			                  " is damaged: it has no length of " + name);
		}
	}
	size_ = checkpoint.size();
	lengths_ = checkpoint.lengths;
	for (const fs::path& path : files::list_folder(folder_)) {
		if (is_temporary(path)) {
			files::remove_file(path);
		}
	}
	for (const char* kind : {"size", "chosen"}) {
		for (const auto& [size, path] : size_files(folder_, kind)) {
			if (size > size_) {
				files::remove_file(path);
			}
		}
	}
	for (const std::string& name : growing_) {
		const fs::path path = folder_ / name;
		const std::uint64_t size = files::size_of_file(path);
		const std::uint64_t length = lengths_.at(name);
		if (size < length) {
			throw MiningError(path.string() + " is damaged: it ends too early");
		}
		if (size > length) {
			files::truncate_file(path, length);
		}
	}
}

// -- the end ------------------------------------------------------------------------

void DiskStore::stop(const std::string& reason, const Progress& progress) {
	// It can be resumed without knowing why it stopped.
	if_possible([&] { describe(stopped, reason, &progress); });
	close();
}

void DiskStore::close() {
	last_.reset();
}

std::vector<std::string> DiskStore::finish(const std::string& reason,
                                           const Progress& progress,
                                           const std::vector<MinedPattern>& patterns,
                                           const std::vector<Link>* links) {
	std::vector<std::string> warnings;
	const auto write = [this](files::File& f, std::string_view data) {
		disk_.write(f, data);
	};
	ResultWriter out(folder_, data_, run_, order_, write, final_suffix);
	close();
	try {
		on_disk([&] {
			disk_.measure();
			out.patterns(pointers(patterns), settings_.importance);
			if (links != nullptr) {
				out.links(*links);
			}
			if (settings_.save_instances != SaveInstances::none) {
				out.chosen(pointers(patterns));
			}
			std::vector<std::string> keep = {data_file, labels_file};
			if (settings_.save_instances == SaveInstances::all) {
				for (std::string& name : final_instances(out, patterns, warnings)) {
					keep.push_back(std::move(name));
				}
			}
			write_text(out.path(run_file),
			           run_text(run_, settings_, finished, reason, &progress), write);
			files::sync_folder(folder_);
			keep.insert(keep.end(), out.names.begin(), out.names.end());
			Lines lines = {{"number", files::hex(run_)}, {"state", finishing}};
			for (const std::string& name : keep) {
				lines.emplace_back("keep", name);
			}
			replace_text(folder_ / checkpoint_file, format_text("checkpoint", lines));
		});
	} catch (...) {
		if_possible([&] { undo(); });
		throw;
	}
	on_disk([&] { settle(folder_); });
	return warnings;
}

// Writes the final files with every instance. Returns the names of files that can stay
// as they are.
std::vector<std::string>
DiskStore::final_instances(ResultWriter& out, const std::vector<MinedPattern>& patterns,
                           std::vector<std::string>& warnings) {
	std::set<std::uint64_t> ids;
	std::set<int> sizes;
	for (const MinedPattern& p : patterns) {
		ids.insert(static_cast<std::uint64_t>(p.id));
		sizes.insert(p.size);
	}
	const Wanted wanted = [&](std::uint64_t id) { return ids.count(id) != 0; };
	const auto paths = size_files(folder_);
	if (settings_.combine) {
		const std::uint64_t before = disk_.used;
		std::vector<fs::path> all;
		for (const auto& item : paths) {
			all.push_back(item.second);
		}
		try {
			join(all, run_, out, all_file, wanted);
			return {};
		} catch (const DiskError& e) {
			disk_.used = before;
			warnings.push_back(std::string("the instance files were not combined: ") +
			                   e.what());
		}
	}
	std::vector<std::string> keep;
	for (int size : sizes) {
		const fs::path& path = paths.at(size);
		if (settings_.extension_graph) {
			keep.push_back(path.filename().string());
		} else {
			join({path}, run_, out, path.filename().string(), wanted);
		}
	}
	return keep;
}

std::optional<Run> open_stopped(const fs::path& given) {
	const fs::path folder = files::plain_path(given);
	const fs::path at = folder / checkpoint_file;
	std::error_code error;
	if (fs::is_regular_file(at, error) && state_of(at) == finishing) {
		settle(folder);
		return std::nullopt;
	}
	Run run(folder);
	if (!run.checkpoint()) {
		throw MiningError("the run in " + folder.string() + " " +
		                  (run.complete() ? "is finished"
		                                  : "ran in memory, so it cannot be resumed"));
	}
	return run;
}

} // namespace itgm::mining

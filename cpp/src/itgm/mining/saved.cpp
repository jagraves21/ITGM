#include "itgm/mining/saved.hpp"

#include <algorithm>
#include <limits>
#include <set>
#include <sstream>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/instances.hpp"
#include "itgm/io/label_maps.hpp"
#include "itgm/io/native.hpp"
#include "itgm/mining/detail/folder.hpp"
#include "itgm/mining/detail/values.hpp"

namespace itgm::mining {

namespace fs = std::filesystem;
namespace files = itgm::detail;

namespace detail {

bool is_there(const fs::path& path) {
	std::error_code error;
	return fs::exists(path, error);
}

bool is_file(const fs::path& path) {
	std::error_code error;
	return fs::is_regular_file(path, error);
}

namespace {

// The size in a name such as size-0001.instances.bin, or -1.
int size_in(const std::string& name, const std::string& kind) {
	const std::string start = kind + "-";
	const std::string end = ".instances.bin";
	if (name.size() < start.size() + 4 + end.size() || name.rfind(start, 0) != 0 ||
	    name.compare(name.size() - end.size(), end.size(), end) != 0) {
		return -1;
	}
	const std::string digits =
	    name.substr(start.size(), name.size() - start.size() - end.size());
	return files::is_digits(digits) && digits.size() < 10 ? std::stoi(digits) : -1;
}

} // namespace

std::string size_file(int size, const std::string& kind) {
	const std::string digits = std::to_string(size);
	return kind + "-" + std::string(digits.size() < 4 ? 4 - digits.size() : 0, '0') +
	       digits + ".instances.bin";
}

std::map<int, fs::path> size_files(const fs::path& folder, const std::string& kind) {
	std::map<int, fs::path> found;
	for (const fs::path& path : files::list_folder(folder)) {
		const int size = size_in(path.filename().string(), kind);
		if (size >= 0) {
			found.emplace(size, path);
		}
	}
	return found;
}

// -- text files ---------------------------------------------------------------------

std::string format_text(const std::string& kind, const Lines& lines) {
	std::string out = "itgm " + kind + " 1\n";
	for (const auto& [key, value] : lines) {
		out += key + (value.empty() ? "" : " " + value) + "\n";
	}
	return out;
}

Lines read_text(const fs::path& path, const std::string& kind) {
	std::istringstream in(files::read_file(path));
	std::string line;
	std::getline(in, line);
	const auto head = files::split_ws(line);
	if (head.size() != 3 || head[0] != "itgm" || head[1] != kind) {
		throw FormatError(path.string() + " is not an ITGM " + kind + " file");
	}
	if (head[2] != "1") {
		throw FormatError(path.string() + " has format version " + head[2] +
		                  ", but this version of itgm reads version 1");
	}
	Lines out;
	while (std::getline(in, line)) {
		if (!line.empty() && line.back() == '\r') {
			line.pop_back();
		}
		const std::size_t space = line.find(' ');
		out.emplace_back(line.substr(0, space),
		                 space == std::string::npos ? "" : line.substr(space + 1));
	}
	return out;
}

Lines progress_lines(const Progress& progress, bool theoretical) {
	Lines out;
	out.emplace_back("uncompressed",
	                 theoretical ? files::float_repr(progress.uncompressed)
	                             : files::format_fixed(progress.uncompressed, 0));
	for (std::size_t i = 0; i < progress.sizes.size(); ++i) {
		const SizeCount& x = progress.sizes[i];
		out.emplace_back("size", std::to_string(i) + " " + std::to_string(x.patterns) +
		                             " " + std::to_string(x.instances));
	}
	out.emplace_back("top", files::join_ints(progress.top, " "));
	return out;
}

std::string run_text(std::uint64_t run, const Settings& settings,
                     const std::string& state, const std::string& reason,
                     const Progress* progress) {
	Lines lines = {{"number", files::hex(run)}};
	for (auto& item : settings.values()) {
		lines.push_back(std::move(item));
	}
	lines.emplace_back("state", state);
	lines.emplace_back("reason", reason);
	if (progress != nullptr) {
		for (auto& item : progress_lines(*progress, settings.theoretical)) {
			lines.push_back(std::move(item));
		}
	}
	return format_text("run", lines);
}

// -- writing ------------------------------------------------------------------------

void check_new(const fs::path& folder) {
	if (is_there(folder / checkpoint_file) || is_there(folder / search_file)) {
		throw MiningError(folder.string() +
		                  " already holds a run that can be resumed; resume it or "
		                  "choose another folder");
	}
	std::error_code error;
	if (is_there(folder) &&
	    (!fs::is_directory(folder, error) || !files::list_folder(folder).empty())) {
		throw MiningError(folder.string() + " is not empty; choose a new folder");
	}
}

void write_text(const fs::path& path, const std::string& text, const Write& write) {
	files::File f(path, files::File::Open::create);
	write(f, text);
	f.sync();
	f.close();
}

Lines data_files(const Dataset& data, const Settings& settings) {
	Lines out = {{data_file, io::format_dataset(data)}};
	if (!settings.initial_patterns.empty()) {
		out.emplace_back(initial_file,
		                 io::format_dataset(Dataset(settings.initial_patterns)));
	}
	if (data.label_maps().any()) {
		out.emplace_back(labels_file, io::format_label_maps(data.label_maps()));
	}
	return out;
}

std::uint64_t run_number(const Settings& settings, const Lines& files) {
	return settings.run_number(files[0].second, settings.initial_patterns.empty()
	                                                ? std::string()
													: files[1].second);
}

std::string graphs_head(const Graph& data) {
	const Alphabets& a = data.alphabets();
	return "itgm dataset 1\nalphabets " + std::to_string(a.vertex()) + " " +
	       std::to_string(a.undirected()) + " " + std::to_string(a.directed()) + "\n";
}

std::string graph_name(int id) {
	return "# pattern " + std::to_string(id) + "\n";
}

std::string graph_text(const Graph& graph) {
	// Without the two lines before the graph.
	const std::string file = io::format_dataset(graph);
	return file.substr(file.find('\n', file.find('\n') + 1) + 1);
}

PatternRecord add_block(const MinedPattern& pattern, std::uint64_t position,
                        std::string& blocks) {
	const std::string name = graph_name(pattern.id);
	const std::string text = graph_text(*pattern.graph);
	blocks += name + text;
	PatternRecord x;
	x.id = static_cast<std::uint64_t>(pattern.id);
	x.position = position + name.size();
	x.graph_length = text.size();
	x.num_instances = pattern.num_instances;
	x.pattern_length = pattern.pattern_length;
	x.data_length = pattern.data_length;
	x.size = static_cast<std::uint32_t>(pattern.size);
	x.flags = (pattern.optimal ? PatternRecord::optimal : 0) |
	          (pattern.hidden ? PatternRecord::hidden : 0);
	return x;
}

std::vector<LinkRecord> forward_links(const std::vector<Link>& links) {
	std::vector<LinkRecord> out;
	out.reserve(links.size());
	for (const auto& [parent, child] : links) {
		out.push_back(
		    {static_cast<std::uint64_t>(parent), static_cast<std::uint64_t>(child)});
	}
	return out;
}

std::vector<LinkRecord> backward_links(const std::vector<Link>& links) {
	std::vector<LinkRecord> out = forward_links(links);
	for (LinkRecord& x : out) {
		std::swap(x.id, x.other);
	}
	std::sort(out.begin(), out.end(), [](const LinkRecord& a, const LinkRecord& b) {
		return a.key() < b.key();
	});
	return out;
}

std::vector<ImportanceRecord>
importance_records(const std::vector<const MinedPattern*>& patterns) {
	std::vector<ImportanceRecord> out;
	for (const MinedPattern* p : patterns) {
		out.push_back({static_cast<std::uint64_t>(p->id), p->importance.value()});
	}
	return out;
}

std::vector<SupportRecord>
support_records(const std::vector<const MinedPattern*>& patterns) {
	std::vector<SupportRecord> out;
	for (const MinedPattern* p : patterns) {
		out.push_back({static_cast<std::uint64_t>(p->id), p->num_graphs});
	}
	return out;
}

std::vector<const MinedPattern*> pointers(const std::vector<MinedPattern>& patterns) {
	std::vector<const MinedPattern*> out;
	for (const MinedPattern& p : patterns) {
		out.push_back(&p);
	}
	return out;
}

ResultWriter::ResultWriter(fs::path folder, const std::shared_ptr<const Joined>& data,
                           std::uint64_t run, ByteOrder order, Write write,
                           std::string suffix)
    : folder_(std::move(folder)), data_(data->graph()), collection_(data->size() > 1),
      run_(run), order_(order), write_(std::move(write)), suffix_(std::move(suffix)),
      packer_(data_) {}

fs::path ResultWriter::path(const std::string& name) {
	names.push_back(name);
	return folder_ / (name + suffix_);
}

InstanceWriter ResultWriter::instance_file(const std::string& name) {
	return InstanceWriter(path(name), run_, number_width(*data_), order_, write_);
}

template <typename Record>
void ResultWriter::records(const std::string& name, FileKind kind,
                           const std::vector<Record>& records) {
	files::File f(path(name), files::File::Open::create);
	write_(f, file_header(kind, run_, order_, 0, records.size()));
	write_(f, pack_records(records, order_));
	f.sync();
	f.close();
}

void ResultWriter::patterns(const Patterns& patterns, bool importance) {
	std::vector<PatternRecord> scores;
	files::File f(path(graphs_file), files::File::Open::create);
	const std::string head = graphs_head(*data_);
	write_(f, head);
	std::uint64_t position = head.size();
	for (const MinedPattern* p : patterns) {
		std::string block;
		scores.push_back(add_block(*p, position, block));
		write_(f, block);
		position += block.size();
	}
	f.sync();
	f.close();
	records(scores_file, FileKind::patterns, scores);
	if (importance) {
		records(importance_file, FileKind::importances, importance_records(patterns));
	}
	if (collection_) {
		records(support_file, FileKind::supports, support_records(patterns));
	}
}

void ResultWriter::links(const std::vector<Link>& links) {
	records(children_file, FileKind::children, forward_links(links));
	records(parents_file, FileKind::parents, backward_links(links));
}

void ResultWriter::lists(const std::string& name, const Patterns& patterns,
                         const Load& load) {
	InstanceWriter dest = instance_file(name);
	for (const MinedPattern* p : patterns) {
		const auto [per_instance, numbers] = packer_.pack(*p->graph, *load(*p));
		dest.add(static_cast<std::uint64_t>(p->id), per_instance, numbers);
	}
	dest.close();
}

void ResultWriter::instances(const Patterns& patterns, const Load& load, bool combine) {
	if (combine) {
		lists(all_file, patterns, load);
		return;
	}
	std::map<int, Patterns> by_size;
	for (const MinedPattern* p : patterns) {
		by_size[p->size].push_back(p);
	}
	for (const auto& [size, alike] : by_size) {
		lists(size_file(size), alike, load);
	}
}

void ResultWriter::chosen(const Patterns& patterns, const std::string& name) {
	lists(name, patterns, [](const MinedPattern& p) {
		std::vector<int> numbers;
		for (const compression::Instance& x : p.instances) {
			numbers.insert(numbers.end(), x.vertices.begin(), x.vertices.end());
			numbers.insert(numbers.end(), x.edges.begin(), x.edges.end());
		}
		return std::make_shared<const InstanceList>(
		    p.graph->num_vertices(), static_cast<int>(p.graph->num_edges()),
		    std::move(numbers));
	});
}

void join(const std::vector<fs::path>& paths, std::uint64_t run, ResultWriter& out,
          const std::string& name, const Wanted& wanted) {
	const std::size_t before = out.names.size();
	try {
		// The file is closed before it is removed, as Windows wants.
		InstanceWriter dest = out.instance_file(name);
		for (const fs::path& path : paths) {
			InstanceFile source(path, run);
			copy_lists(source, dest, wanted);
		}
		dest.close();
	} catch (...) {
		const fs::path path = out.path(name);
		out.names.resize(before);
		if (is_there(path)) {
			files::remove_file(path);
		}
		throw;
	}
}

} // namespace detail

using namespace detail;

void save_result(const MiningResult& result, const fs::path& given) {
	const fs::path folder = files::plain_path(given);
	if (!result.origin) {
		throw MiningError("the result does not come from a search");
	}
	const Settings& settings = result.origin->settings;
	if (result.origin->folder) {
		throw MiningError("the result is already saved in " +
		                  result.origin->folder->string());
	}
	check_new(folder);
	const Lines texts = data_files(*result.origin->data->dataset(), settings);
	const std::uint64_t run = run_number(settings, texts);
	Progress progress{result.uncompressed, result.sizes, {}};
	for (const MinedPattern& p : result.patterns) {
		progress.top.push_back(p.id);
	}
	const std::string text = run_text(
	    run, settings, result.complete ? finished : stopped, result.stopped, &progress);
	files::make_folder(folder);
	for (const auto& [name, content] : texts) {
		write_text(folder / name, content);
	}
	ResultWriter out(folder, result.origin->data, run);
	auto patterns = pointers(result.extension_graph ? result.extension_graph->patterns
	                                                : result.patterns);
	std::sort(
	    patterns.begin(), patterns.end(),
	    [](const MinedPattern* a, const MinedPattern* b) { return a->id < b->id; });
	out.patterns(patterns, settings.importance);
	if (result.extension_graph) {
		out.links(result.extension_graph->links);
	}
	if (settings.save_instances != SaveInstances::none) {
		out.chosen(patterns);
	}
	if (settings.save_instances == SaveInstances::all) {
		out.instances(
		    patterns, [&](const MinedPattern& p) { return result.instances.at(p.id); },
		    settings.combine);
	}
	write_text(folder / run_file, text); // last: without it, the folder is not a run
}

// -- reading ------------------------------------------------------------------------

namespace {

Progress parse_progress(const Values& values, const Lines& lines) {
	Progress out;
	out.uncompressed = values.real(values.text("uncompressed"));
	for (const auto& [key, value] : lines) {
		if (key == "size") {
			const auto fields = files::split_ws(value);
			if (fields.size() != 3) {
				throw values.damaged("a size has no counts");
			}
			out.sizes.push_back({static_cast<std::size_t>(values.number(fields[1])),
			                     values.number(fields[2])});
		}
	}
	out.top = values.ints(values.text("top"));
	return out;
}

} // namespace

SavedCheckpoint SavedCheckpoint::read(const fs::path& path) {
	const Lines lines = read_text(path, "checkpoint");
	const Values values(path, lines);
	SavedCheckpoint out;
	out.run = values.number(values.text("number"), 16);
	out.state = values.text("state");
	for (const auto& [key, value] : lines) {
		if (key == "keep") {
			out.keep.push_back(value);
		}
	}
	if (out.state == finishing) {
		return out;
	}
	out.progress = parse_progress(values, lines);
	out.next_id = values.small(values.text("next"));
	for (const auto& [key, value] : lines) {
		if (key == "length") {
			const auto fields = files::split_ws(value);
			if (fields.size() != 2) {
				throw values.damaged("a file has no length");
			}
			out.lengths[fields[0]] = values.number(fields[1]);
		} else if (key == "beam") {
			const std::vector<int> ids = values.ints(value);
			out.beam.emplace(ids.begin(), ids.end());
		} else if (key == "smallest") {
			std::vector<int> numbers = values.ints(value);
			if (numbers.empty()) {
				throw values.damaged("a smallest instance has no pattern");
			}
			const int id = numbers[0];
			numbers.erase(numbers.begin());
			out.smallest[id] = std::move(numbers);
		} else if (key == "automorphisms") {
			const auto fields = split_at(value, " / ");
			auto& found = out.generators[values.small(fields[0])];
			for (std::size_t i = 1; i < fields.size(); ++i) {
				found.push_back(values.ints(fields[i]));
			}
		}
	}
	return out;
}

Run::Run(const fs::path& folder) : folder_(files::plain_path(folder)) {
	const fs::path path = folder_ / run_file;
	if (!is_file(path)) {
		throw MiningError(folder_.string() + " holds no saved run: it has no " +
		                  run_file);
	}
	const Lines lines = read_text(path, "run");
	const Values values(path, lines);
	settings_ = Settings::parse(values.all());
	number_ = values.number(values.text("number"), 16);
	state_ = values.text("state");
	stopped_ = values.text("reason");
	const fs::path at = folder_ / checkpoint_file;
	if (is_file(at)) {
		checkpoint_ = SavedCheckpoint::read(at);
		if (checkpoint_->run != number_) {
			throw FormatError(at.string() + " belongs to another run");
		}
		if (checkpoint_->state == finishing) {
			throw MiningError("the run in " + folder_.string() +
			                  " was stopped while it wrote its results; resume it to "
			                  "finish");
		}
		progress_ = checkpoint_->progress;
	} else {
		progress_ = parse_progress(values, lines);
	}
	const fs::path names = folder_ / labels_file;
	joined_ = std::make_shared<const Joined>(std::make_shared<const Dataset>(
	    io::read_dataset((folder_ / data_file).string(),
		                 is_file(names) ? std::optional<std::string>(names.string())
		                                : std::nullopt)));
	if (values.all().count("initial-patterns") != 0) {
		settings_.initial_patterns =
		    io::read_dataset((folder_ / initial_file).string()).graphs();
	}
	graphs_head_ = graphs_head(data());
}

bool Run::unfinished() const {
	return checkpoint_ || is_file(folder_ / search_file);
}

void Run::close() {
	graphs_.reset();
	scores_.reset();
	importances_.reset();
	supports_.reset();
	children_.reset();
	parents_.reset();
	instance_files_.clear();
}

std::optional<std::uint64_t> Run::length_of(const std::string& file) const {
	if (!checkpoint_) {
		return std::nullopt;
	}
	const auto it = checkpoint_->lengths.find(file);
	if (it == checkpoint_->lengths.end()) {
		throw FormatError((folder_ / checkpoint_file).string() +
		                  " is damaged: it has no length of " + file);
	}
	return it->second;
}

RecordFile<PatternRecord>& Run::scores() {
	if (!scores_) {
		scores_ = std::make_unique<RecordFile<PatternRecord>>(
		    folder_ / scores_file, FileKind::patterns, number_, length_of(scores_file));
	}
	return *scores_;
}

RecordFile<ImportanceRecord>& Run::importances() {
	if (!importances_) {
		importances_ = std::make_unique<RecordFile<ImportanceRecord>>(
		    folder_ / importance_file, FileKind::importances, number_,
		    length_of(importance_file));
	}
	return *importances_;
}

RecordFile<SupportRecord>& Run::supports() {
	if (!supports_) {
		supports_ = std::make_unique<RecordFile<SupportRecord>>(
		    folder_ / support_file, FileKind::supports, number_,
		    length_of(support_file));
	}
	return *supports_;
}

RecordFile<LinkRecord>& Run::link_file(bool children) {
	auto& file = children ? children_ : parents_;
	if (!file) {
		const std::string& name = children ? children_file : parents_file;
		file = std::make_unique<RecordFile<LinkRecord>>(
		    folder_ / name, children ? FileKind::children : FileKind::parents, number_,
		    length_of(name));
	}
	return *file;
}

InstanceFile& Run::instance_file(const fs::path& path) {
	auto& file = instance_files_[path];
	if (!file) {
		file = std::make_unique<InstanceFile>(path, number_);
	}
	return *file;
}

// -- patterns -----------------------------------------------------------------------

MinedPattern Run::pattern_of(const PatternRecord& record) {
	if (!graphs_) {
		graphs_ = std::make_unique<files::File>(folder_ / graphs_file,
		                                        files::File::Open::read);
	}
	const std::string id = std::to_string(record.id);
	const auto damaged = [&](const std::string& how) {
		return FormatError((folder_ / graphs_file).string() +
		                   " is damaged at pattern " + id + ": " + how);
	};
	const auto most = static_cast<std::uint64_t>(std::numeric_limits<int>::max());
	if (record.id > most || record.size > most) {
		throw scores().error("is damaged: pattern " + id + " cannot be that large");
	}
	if (record.graph_length > graphs_->size()) {
		throw damaged("the file ends too early");
	}
	graphs_->seek(record.position);
	std::istringstream text(
	    graphs_head_ + graphs_->read(static_cast<std::size_t>(record.graph_length)));
	MinedPattern p;
	try {
		p.graph = std::make_shared<const Graph>(io::read_dataset(text)[0]);
	} catch (const GraphError& e) {
		throw damaged(e.what());
	}
	if (settings_.importance) {
		const auto found = importances().find(record.id);
		if (!found) {
			throw importances().error("lacks pattern " + id);
		}
		p.importance = found->importance;
	}
	if (collection()) {
		const auto found = supports().find(record.id);
		if (!found || found->graphs == 0) {
			throw supports().error("lacks pattern " + id);
		}
		p.num_graphs = static_cast<std::size_t>(found->graphs);
	}
	p.id = static_cast<int>(record.id);
	p.size = static_cast<int>(record.size);
	p.pattern_length = record.pattern_length;
	p.data_length = record.data_length;
	p.uncompressed = uncompressed();
	p.num_instances = static_cast<std::size_t>(record.num_instances);
	p.optimal = (record.flags & PatternRecord::optimal) != 0;
	p.hidden = (record.flags & PatternRecord::hidden) != 0;
	return p;
}

std::size_t Run::size() {
	return scores().size();
}

std::vector<MinedPattern> Run::patterns(std::size_t first, std::size_t count) {
	std::vector<MinedPattern> out;
	for (const PatternRecord& x : scores().records(first, count)) {
		out.push_back(pattern_of(x));
	}
	return out;
}

MinedPattern Run::pattern(int id) {
	const auto found = scores().find(static_cast<std::uint64_t>(id));
	if (id < 0 || !found) {
		throw MiningError(folder_.string() + " has no pattern " + std::to_string(id));
	}
	return pattern_of(*found);
}

std::vector<MinedPattern> Run::top() {
	std::vector<MinedPattern> out;
	for (int id : progress_.top) {
		out.push_back(pattern(id));
	}
	return out;
}

// -- instances ----------------------------------------------------------------------

// The list of a pattern in one file, or nothing if it is not there.
std::optional<InstanceList> Run::list(const fs::path& path, const MinedPattern& p) {
	if (!is_file(path)) {
		return std::nullopt;
	}
	InstanceFile& file = instance_file(path);
	const auto record = file.find(static_cast<std::uint64_t>(p.id));
	if (!record) {
		return std::nullopt;
	}
	if (!packer_) {
		packer_ = std::make_unique<RowPacker>(joined_->graph());
	}
	auto numbers = file.numbers(*record);
	try {
		return packer_->unpack(*p.graph, static_cast<int>(record->per_instance),
		                       std::move(numbers));
	} catch (const FormatError& e) {
		throw file.error("is damaged at pattern " + std::to_string(p.id) + ": " +
		                 e.what());
	}
}

InstanceList Run::chosen(int id) {
	const MinedPattern p = pattern(id);
	auto found =
	    list(folder_ / (checkpoint_ ? size_file(p.size, "chosen") : chosen_file), p);
	if (!found) {
		throw MiningError("the chosen instances of pattern " + std::to_string(id) +
		                  " were not saved");
	}
	return std::move(*found);
}

InstanceList Run::instances(int id) {
	const MinedPattern p = pattern(id);
	std::vector<fs::path> paths = {folder_ / all_file, folder_ / size_file(p.size)};
	for (const auto& item : size_files(folder_, lists_kind)) {
		paths.push_back(item.second);
	}
	for (const fs::path& path : paths) {
		if (auto found = list(path, p)) {
			return std::move(*found);
		}
	}
	throw MiningError(
	    settings_.save_instances != SaveInstances::none
	        ? "the run did not save every instance of pattern " + std::to_string(id) +
	              ", only the chosen ones; that takes "
	              "save_instances=\"all\""
			: "the run did not save the instances of pattern " + std::to_string(id));
}

MinedPattern Run::with_instances(MinedPattern p) {
	if (settings_.save_instances != SaveInstances::none || unfinished()) {
		p.instances = chosen(p.id).instances();
	}
	return p;
}

// -- the extension graph ------------------------------------------------------------

std::vector<int> Run::linked(bool children, int id) {
	if (!settings_.extension_graph) {
		throw MiningError("the run did not save the extension graph; that takes "
		                  "extension_graph=True");
	}
	pattern(id);
	std::vector<int> out;
	for (const LinkRecord& x :
	     link_file(children).records_of(static_cast<std::uint64_t>(id))) {
		out.push_back(static_cast<int>(x.other));
	}
	return out;
}

std::vector<int> Run::children(int id) {
	return linked(true, id);
}

std::vector<int> Run::parents(int id) {
	return linked(false, id);
}

std::vector<Link> Run::links() {
	std::vector<Link> out;
	for (const LinkRecord& x : link_file(true).records()) {
		out.emplace_back(static_cast<int>(x.id), static_cast<int>(x.other));
	}
	return out;
}

// -- everything ---------------------------------------------------------------------

MiningResult Run::result() {
	MiningResult out;
	for (MinedPattern& p : top()) {
		out.patterns.push_back(with_instances(std::move(p)));
	}
	out.uncompressed = uncompressed();
	out.largest_size = static_cast<int>(sizes().size()) - 1;
	out.complete = complete();
	out.stopped = stopped_;
	out.sizes = sizes();
	if (settings_.extension_graph) {
		ExtensionGraph graph;
		for (MinedPattern& p : patterns()) {
			graph.patterns.push_back(with_instances(std::move(p)));
		}
		graph.links = links();
		out.extension_graph = std::move(graph);
	}
	out.origin = std::make_shared<const Origin>(Origin{joined_, settings_, folder_});
	return out;
}

std::vector<fs::path> Run::export_pattern(int id, const fs::path& given,
                                          std::optional<bool> every) {
	const MinedPattern p = pattern(id);
	const bool all = every.value_or(settings_.save_instances == SaveInstances::all);
	const InstanceList found = all ? instances(id) : chosen(id);
	const std::string path = files::plain_path(given).string();
	std::vector<fs::path> out = {path + ".itgm", path + ".instances"};
	std::optional<std::string> names;
	const LabelMaps& maps = dataset()->label_maps();
	if (maps.any()) {
		names = path + ".labels";
		out.emplace_back(*names);
	}
	io::write_dataset(Dataset(*p.graph, maps), out[0].string(), names);
	if (collection()) {
		io::write_collection_instances(joined_->split(found.instances()),
		                               out[1].string());
	} else {
		io::write_instances(found.instances(), out[1].string());
	}
	return out;
}

// -- combining and checking ---------------------------------------------------------

bool combine_run(const fs::path& given) {
	std::vector<fs::path> paths;
	{
		const Run run(given);
		const fs::path& folder = run.folder();
		if (run.unfinished()) {
			throw MiningError("the run in " + folder.string() +
			                  " has not finished, and needs its files as they are; "
			                  "resume it first");
		}
		for (const auto& item : size_files(folder)) {
			paths.push_back(item.second);
		}
		if (paths.empty()) {
			return false;
		}
		if (!is_there(folder / all_file)) {
			std::uint64_t needed = 0;
			for (const fs::path& path : paths) {
				needed += files::size_of_file(path);
			}
			const std::uint64_t free = files::free_space(folder);
			if (needed > free) {
				throw MiningError("the combined file needs " +
				                  files::with_commas(needed) + " bytes, but only " +
				                  files::with_commas(free) + " are free");
			}
			ResultWriter out(folder, run.joined(), run.number(), machine_order(),
			                 plain_write, part_suffix);
			join(paths, run.number(), out, all_file);
			files::replace_file(folder / (all_file + part_suffix), folder / all_file);
		}
	}
	for (const fs::path& path : paths) {
		files::remove_file(path);
	}
	return true;
}

// The instance files that the run should have.
std::vector<fs::path> Run::instance_files() {
	std::vector<fs::path> found;
	if (checkpoint_) {
		const int last = checkpoint_->size();
		for (const char* kind : {"chosen", "size"}) {
			for (const auto& [size, path] : size_files(folder_, kind)) {
				if (size <= last) {
					found.push_back(path);
				}
			}
		}
		if (last >= 0 && !is_there(folder_ / size_file(last))) {
			found.push_back(folder_ / size_file(last)); // missing, which will be told
		}
		return found;
	}
	if (unfinished()) {
		found.push_back(folder_ / chosen_file);
		for (const auto& item : size_files(folder_, lists_kind)) {
			found.push_back(item.second);
		}
		return found;
	}
	if (settings_.save_instances != SaveInstances::none) {
		found.push_back(folder_ / chosen_file);
	}
	if (settings_.save_instances == SaveInstances::all) {
		if (is_there(folder_ / all_file)) {
			found.push_back(folder_ / all_file);
			return found;
		}
		std::set<std::uint32_t> sizes;
		for (const PatternRecord& x : scores().records()) {
			sizes.insert(x.size);
		}
		for (std::uint32_t size : sizes) {
			found.push_back(folder_ / size_file(static_cast<int>(size)));
		}
	}
	return found;
}

std::vector<std::string> check_run(const fs::path& folder) {
	std::vector<std::string> problems;
	const auto attempt = [&](const auto& action) {
		try {
			action();
		} catch (const FileError& e) {
			problems.push_back(e.filename() + ": " + e.what());
		} catch (const GraphError& e) {
			problems.emplace_back(e.what());
		} catch (const MiningError& e) {
			problems.emplace_back(e.what());
		}
	};
	const auto sorted = [&](auto& file) {
		const std::string problem = file.check();
		if (!problem.empty()) {
			problems.push_back(problem);
		}
	};
	Run run(folder);
	const fs::path data = run.folder() / data_file;
	const fs::path initial = run.folder() / initial_file;
	const bool given = !run.settings().initial_patterns.empty();
	if (run.settings().run_number(files::read_file(data),
	                              given ? files::read_file(initial) : "") !=
	    run.number()) {
		problems.push_back(data.string() + (given ? ", " + initial.string() : "") +
		                   " or the settings in " + run_file +
		                   " changed after the run");
	}
	std::map<std::uint64_t, MinedPattern> saved;
	attempt([&] {
		sorted(run.scores());
		if (run.settings().importance) {
			sorted(run.importances());
		}
		if (run.collection()) {
			sorted(run.supports());
		}
		for (MinedPattern& p : run.patterns()) {
			saved.emplace(static_cast<std::uint64_t>(p.id), std::move(p));
		}
		for (const auto& [id, p] : saved) {
			const std::size_t most = std::min(run.dataset()->size(), p.num_instances);
			if (run.collection() && (p.num_graphs < 1 || p.num_graphs > most)) {
				problems.push_back((run.folder() / support_file).string() +
				                   " says that " + std::to_string(p.num_graphs) +
				                   " graphs have pattern " + std::to_string(id) +
				                   ", which cannot be");
			}
		}
		std::optional<int> missing;
		for (int id : run.progress().top) {
			if (saved.count(static_cast<std::uint64_t>(id)) == 0) {
				missing = std::min(id, missing.value_or(id));
			}
		}
		if (missing) {
			problems.push_back(scores_file + " lacks pattern " +
			                   std::to_string(*missing));
		}
	});
	if (run.settings().extension_graph) {
		for (bool children : {true, false}) {
			attempt([&] {
				auto& file = run.link_file(children);
				sorted(file);
				const auto links = file.records();
				if (std::any_of(links.begin(), links.end(), [&](const LinkRecord& x) {
					    return saved.count(x.id) == 0 || saved.count(x.other) == 0;
				    })) {
					problems.push_back(file.path().string() +
					                   " names a pattern that is not saved");
				}
			});
		}
	}
	for (const fs::path& path : run.instance_files()) {
		attempt([&] {
			InstanceFile& file = run.instance_file(path);
			sorted(file);
			for (const ListRecord& x : file.records()) {
				const auto it = saved.find(x.id);
				if (it == saved.end() &&
				    path.filename().string().rfind(lists_kind, 0) == 0) {
					attempt([&] { file.numbers(x); });
					continue;
				}
				if (it == saved.end()) {
					problems.push_back(path.string() + " has instances of pattern " +
					                   std::to_string(x.id) + ", which is not saved");
					continue;
				}
				attempt([&] { run.list(path, it->second); });
			}
		});
	}
	return problems;
}

} // namespace itgm::mining

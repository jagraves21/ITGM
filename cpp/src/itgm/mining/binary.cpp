#include "itgm/mining/binary.hpp"

#include "itgm/detail/checksums.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::mining {

using itgm::detail::File;
using itgm::detail::hex;

namespace {

constexpr std::uint32_t mark = 0x01020304;
constexpr std::uint16_t version = 1;

const char* kind_name(FileKind kind) {
	switch (kind) {
	case FileKind::instances:
		return "ITGMINST";
	case FileKind::patterns:
		return "ITGMPATT";
	case FileKind::children:
		return "ITGMCHLD";
	case FileKind::parents:
		return "ITGMPRNT";
	case FileKind::importances:
		return "ITGMIMPT";
	case FileKind::supports:
		return "ITGMGRPH";
	}
	return "";
}

template <typename T>
void pack_as(const std::vector<int>& numbers, Packer& out) {
	for (int x : numbers) {
		out.put(static_cast<T>(x));
	}
}

std::string to_bytes(const std::vector<int>& numbers, int width, ByteOrder order) {
	std::string out;
	out.reserve(numbers.size() * static_cast<std::size_t>(width));
	Packer packer(out, order);
	if (width == 2) {
		pack_as<std::uint16_t>(numbers, packer);
	} else {
		pack_as<std::int32_t>(numbers, packer);
	}
	return out;
}

std::vector<int> from_bytes(const std::string& data, int width, ByteOrder order) {
	std::vector<int> out(data.size() / static_cast<std::size_t>(width));
	Unpacker in(data, order);
	for (int& x : out) {
		x = width == 2 ? in.take<std::uint16_t>() : in.take<std::int32_t>();
	}
	return out;
}

} // namespace

ByteOrder machine_order() {
	const std::uint16_t one = 1;
	unsigned char first = 0;
	std::memcpy(&first, &one, 1);
	return first == 1 ? ByteOrder::little : ByteOrder::big;
}

// -- records ------------------------------------------------------------------------

void ListRecord::pack(Packer& out) const {
	out.put(id);
	out.put(count);
	out.put(position);
	out.put(per_instance);
	out.put(checksum);
}

ListRecord ListRecord::unpack(Unpacker& in) {
	ListRecord x;
	x.id = in.take<std::uint64_t>();
	x.count = in.take<std::uint64_t>();
	x.position = in.take<std::uint64_t>();
	x.per_instance = in.take<std::uint32_t>();
	x.checksum = in.take<std::uint32_t>();
	return x;
}

void PatternRecord::pack(Packer& out) const {
	out.put(id);
	out.put(position);
	out.put(graph_length);
	out.put(num_instances);
	out.put(pattern_length);
	out.put(data_length);
	out.put(size);
	out.put(flags);
}

PatternRecord PatternRecord::unpack(Unpacker& in) {
	PatternRecord x;
	x.id = in.take<std::uint64_t>();
	x.position = in.take<std::uint64_t>();
	x.graph_length = in.take<std::uint64_t>();
	x.num_instances = in.take<std::uint64_t>();
	x.pattern_length = in.take<double>();
	x.data_length = in.take<double>();
	x.size = in.take<std::uint32_t>();
	x.flags = in.take<std::uint32_t>();
	return x;
}

void LinkRecord::pack(Packer& out) const {
	out.put(id);
	out.put(other);
}

LinkRecord LinkRecord::unpack(Unpacker& in) {
	LinkRecord x;
	x.id = in.take<std::uint64_t>();
	x.other = in.take<std::uint64_t>();
	return x;
}

void ImportanceRecord::pack(Packer& out) const {
	out.put(id);
	out.put(importance);
}

ImportanceRecord ImportanceRecord::unpack(Unpacker& in) {
	ImportanceRecord x;
	x.id = in.take<std::uint64_t>();
	x.importance = in.take<double>();
	return x;
}

void SupportRecord::pack(Packer& out) const {
	out.put(id);
	out.put(graphs);
}

SupportRecord SupportRecord::unpack(Unpacker& in) {
	SupportRecord x;
	x.id = in.take<std::uint64_t>();
	x.graphs = in.take<std::uint64_t>();
	return x;
}

std::string file_header(FileKind kind, std::uint64_t run, ByteOrder order, int width,
                        std::uint64_t count, std::uint64_t first) {
	std::string out = kind_name(kind);
	Packer packer(out, order);
	packer.put(mark);
	packer.put(version);
	packer.put(static_cast<std::uint16_t>(width));
	packer.put(count);
	packer.put(first);
	packer.put(run);
	return out;
}

int number_width(const Graph& data) {
	const std::size_t most =
	    std::max(static_cast<std::size_t>(data.num_vertices()), data.num_edges());
	return most <= std::size_t{1} << 16 ? 2 : 4;
}

void plain_write(File& f, std::string_view data) {
	f.write(data);
}

// -- reading ------------------------------------------------------------------------

BinaryFile::BinaryFile(const std::filesystem::path& path, FileKind kind,
                       std::size_t record_length, std::optional<std::uint64_t> run,
                       std::optional<std::uint64_t> length)
    : file_(path, File::Open::read) {
	const std::uint64_t size = file_.size();
	const std::string head = file_.read(header_size);
	const std::string name = kind_name(kind);
	if (head.substr(0, 8) != name.substr(0, head.size())) {
		throw error("is not an ITGM file of the kind " + name);
	}
	if (head.size() < header_size) {
		throw error("is damaged: it ends inside its header");
	}
	bool known = false;
	int found_version = 0;
	for (ByteOrder order : {ByteOrder::little, ByteOrder::big}) {
		Unpacker in(std::string_view(head).substr(8), order);
		if (in.take<std::uint32_t>() == mark) {
			known = true;
			order_ = order;
			found_version = in.take<std::uint16_t>();
			width_ = in.take<std::uint16_t>();
			count_ = in.take<std::uint64_t>();
			first_ = in.take<std::uint64_t>();
			run_ = in.take<std::uint64_t>();
			break;
		}
	}
	if (!known) {
		throw error("is damaged: its byte-order mark is wrong");
	}
	if (found_version != version) {
		throw error("has format version " + std::to_string(found_version) +
		            ", but this version of itgm reads version " +
		            std::to_string(version));
	}
	if (run && *run != run_) {
		throw error("belongs to another run (" + hex(run_) + ", not " + hex(*run) +
		            ")");
	}
	if (kind == FileKind::instances ? width_ != 2 && width_ != 4 : width_ != 0) {
		throw error("is damaged: it has " + std::to_string(width_) +
		            "-byte instance numbers");
	}
	if (length) {
		first_ = header_size;
		count_ = (std::max(*length, header_size) - header_size) / record_length;
	}
	if (first_ < header_size || first_ > size ||
	    count_ > (size - first_) / record_length) {
		throw error("is damaged: it ends before its last record");
	}
}

FormatError BinaryFile::error(const std::string& message) const {
	return FormatError(path().string() + " " + message);
}

std::string BinaryFile::bytes_at(std::uint64_t position, std::uint64_t length) {
	file_.seek(position);
	std::string data = file_.read(static_cast<std::size_t>(length));
	if (data.size() != length) {
		throw error("is damaged: it ends too early");
	}
	return data;
}

std::vector<int> InstanceFile::numbers(const ListRecord& record) {
	const auto fail = [&](const std::string& message) {
		return error("is damaged: the " + message);
	};
	const std::string id = std::to_string(record.id);
	const auto row = std::uint64_t{record.per_instance} * std::uint64_t(width());
	if (record.position > first() ||
	    (row != 0 && record.count > (first() - record.position) / row)) {
		throw fail("list of pattern " + id + " is too long");
	}
	const std::string data = bytes_at(record.position, record.count * row);
	if (itgm::detail::crc32(data) != record.checksum) {
		throw fail("instances of pattern " + id + " do not match their checksum");
	}
	return from_bytes(data, width(), order());
}

// -- writing ------------------------------------------------------------------------

InstanceWriter::InstanceWriter(const std::filesystem::path& path, std::uint64_t run,
                               int width, ByteOrder order, Write write)
    : file_(path, File::Open::create), run_(run), width_(width), order_(order),
      write_(std::move(write)) {
	put(file_header(FileKind::instances, run_, order_, width_));
}

void InstanceWriter::put(std::string_view data) {
	write_(file_, data);
	end_ += data.size();
}

void InstanceWriter::align() {
	if (end_ % 8 != 0) {
		put(std::string(static_cast<std::size_t>(8 - end_ % 8), '\0'));
	}
}

void InstanceWriter::add(std::uint64_t id, int per_instance,
                         const std::vector<int>& numbers) {
	align();
	const std::string data = to_bytes(numbers, width_, order_);
	records_[id] = {id, numbers.size() / static_cast<std::size_t>(per_instance), end_,
	                static_cast<std::uint32_t>(per_instance),
	                itgm::detail::crc32(data)};
	put(data);
}

std::pair<int, std::vector<int>> InstanceWriter::load(std::uint64_t id) {
	const ListRecord& x = records_.at(id);
	file_.seek(x.position);
	const std::string data = file_.read(static_cast<std::size_t>(
	    x.count * x.per_instance * static_cast<std::uint64_t>(width_)));
	file_.seek_end();
	return {static_cast<int>(x.per_instance), from_bytes(data, width_, order_)};
}

void InstanceWriter::close() {
	align();
	const std::uint64_t first = end_;
	std::vector<ListRecord> records;
	for (const auto& item : records_) {
		records.push_back(item.second);
	}
	put(pack_records(records, order_));
	file_.seek(0);
	file_.write(
	    file_header(FileKind::instances, run_, order_, width_, records.size(), first));
	file_.sync();
	file_.close();
}

void copy_lists(InstanceFile& source, InstanceWriter& dest, const Wanted& wanted) {
	for (const ListRecord& x : source.records()) {
		if (wanted(x.id)) {
			dest.add(x.id, static_cast<int>(x.per_instance), source.numbers(x));
		}
	}
}

// -- leaving out edges --------------------------------------------------------------

std::size_t RowPacker::EndsHash::operator()(const Ends& ends) const {
	std::uint64_t h = 0;
	for (const auto& [v, role] : ends) {
		h = (h ^
		     (static_cast<std::uint64_t>(v) * 4 + static_cast<std::uint64_t>(role))) *
		    0x9E3779B97F4A7C15U;
		h ^= h >> 32;
	}
	return static_cast<std::size_t>(h);
}

RowPacker::RowPacker(std::shared_ptr<const Graph> data) : data_(std::move(data)) {
	const auto add = [&](std::vector<int>& edges, int e) {
		edges.push_back(e);
		parallel_ = parallel_ || edges.size() > 1;
	};
	for (std::size_t i = 0; i < data_->num_edges(); ++i) {
		const int e = static_cast<int>(i);
		const Ends ends = edge_ends(data_->edges()[i]);
		if (ends.size() != 2) {
			add(at_[ends], e);
			continue;
		}
		const auto [u, r] = ends[0];
		const auto [v, s] = ends[1];
		add(pairs_[static_cast<std::size_t>(4 * r + s)][pair_key(u, v)], e);
		add(pairs_[static_cast<std::size_t>(4 * s + r)][pair_key(v, u)], e);
	}
}

std::uint64_t RowPacker::pair_key(int u, int v) const {
	return static_cast<std::uint64_t>(u) *
	           static_cast<std::uint64_t>(data_->num_vertices()) +
	       static_cast<std::uint64_t>(v);
}

// The data's edges with these ends, by number.
const std::vector<int>& RowPacker::alike(const Ends& ends) const {
	static const std::vector<int> none;
	if (ends.size() == 2) {
		const auto& at =
		    pairs_[static_cast<std::size_t>(4 * ends[0].second + ends[1].second)];
		const auto it = at.find(pair_key(ends[0].first, ends[1].first));
		return it == at.end() ? none : it->second;
	}
	Ends sorted = ends;
	std::sort(sorted.begin(), sorted.end());
	const auto it = at_.find(sorted);
	return it == at_.end() ? none : it->second;
}

namespace {

bool includes(const IntSet& all, const IntSet& some) {
	return std::includes(all.begin(), all.end(), some.begin(), some.end());
}

} // namespace

std::pair<int, std::vector<int>> RowPacker::pack(const Graph& pattern,
                                                 const InstanceList& instances) const {
	const auto n = static_cast<std::size_t>(instances.num_vertices());
	const std::size_t width = instances.width();
	const std::vector<int>& numbers = instances.numbers();
	// Whether the edge e could be another one that also has the labels.
	const auto has_choice = [&](int e, const IntSet& labels) {
		const auto& edges = data_->edges();
		const auto& others = alike(edge_ends(edges[static_cast<std::size_t>(e)]));
		return others.size() > 1 &&
		       std::count_if(others.begin(), others.end(), [&](int f) {
			       return includes(edges[static_cast<std::size_t>(f)].labels(), labels);
		       }) > 1;
	};
	if (parallel_) {
		for (std::size_t k = 0; k < pattern.num_edges(); ++k) {
			for (std::size_t i = n + k; i < numbers.size(); i += width) {
				if (has_choice(numbers[i], pattern.edges()[k].labels())) {
					return {static_cast<int>(width), numbers};
				}
			}
		}
	}
	std::vector<int> out;
	out.reserve(n * instances.size());
	for (std::size_t i = 0; i < instances.size(); ++i) {
		out.insert(out.end(), instances.vertices(i), instances.edges(i));
	}
	return {static_cast<int>(n), std::move(out)};
}

InstanceList RowPacker::unpack(const Graph& pattern, int per_instance,
                               std::vector<int> numbers) const {
	const auto n = static_cast<std::size_t>(pattern.num_vertices());
	const std::size_t m = pattern.num_edges();
	const std::size_t width = n + m;
	const auto given = static_cast<std::size_t>(per_instance);
	if (given != width && given != n) {
		throw FormatError("an instance of a pattern with " + std::to_string(n) +
		                  " vertices and " + std::to_string(m) + " edges cannot have " +
		                  std::to_string(per_instance) + " numbers");
	}
	for (std::size_t i = 0; i < numbers.size(); ++i) {
		const bool vertex = i % given < n;
		const std::size_t limit = vertex
		                              ? static_cast<std::size_t>(data_->num_vertices())
		                              : data_->num_edges();
		if (numbers[i] < 0 || static_cast<std::size_t>(numbers[i]) >= limit) {
			throw FormatError(std::string("an instance uses ") +
			                  (vertex ? "a vertex" : "an edge") +
			                  " that the data lacks");
		}
	}
	const int vertices = pattern.num_vertices();
	const int edges = static_cast<int>(m);
	if (given == width) {
		return InstanceList(vertices, edges, std::move(numbers));
	}
	std::vector<int> out(numbers.size() / n * width);
	for (std::size_t i = 0; i * n < numbers.size(); ++i) {
		std::copy_n(numbers.begin() + static_cast<std::ptrdiff_t>(i * n), n,
		            out.begin() + static_cast<std::ptrdiff_t>(i * width));
	}
	for (std::size_t k = 0; k < m; ++k) {
		const Edge& edge = pattern.edges()[k];
		const Ends roles = edge_ends(edge);
		Ends ends = roles;
		for (std::size_t row = 0; row < out.size(); row += width) {
			for (std::size_t j = 0; j < roles.size(); ++j) {
				ends[j].first = out[row + static_cast<std::size_t>(roles[j].first)];
			}
			const std::vector<int>& found = alike(ends);
			const auto e =
			    found.size() == 1
			        ? found.begin()
			        : std::find_if(found.begin(), found.end(), [&](int f) {
				          return includes(
				              data_->edges()[static_cast<std::size_t>(f)].labels(),
				              edge.labels());
			          });
			if (e == found.end()) {
				throw FormatError("an instance uses an edge that the data lacks");
			}
			out[row + n + k] = *e;
		}
	}
	return InstanceList(vertices, edges, std::move(out));
}

} // namespace itgm::mining

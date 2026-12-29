// itgm/mining/binary.hpp -- the binary files of a results folder.
//
// Every .bin file starts with the same 40-byte header:
//
//     name of the format                               8 bytes
//     byte-order mark, the number 0x01020304           4
//     format version                                   2
//     bytes per instance number, 0 if there are none   2
//     number of records                                8
//     position of the first record                     8
//     run number (see Settings::run_number)            8
//
// Its records all have the same length and are sorted by pattern ID, so a program can
// search them without reading the whole file. Numbers are written in the byte order of
// the machine, which the mark tells; a machine with the other order swaps the bytes as
// it reads.
//
// In an instance file (.instances.bin), the instances of one pattern after another come
// first, each list starting at a multiple of 8 bytes. The records at the end are the
// manifest, a ListRecord for each pattern. An instance is the data vertices that play
// pattern vertices 0, 1, 2, .... The data edges that play the pattern's edges follow
// only if some instance in the list has parallel edges to choose from (see RowPacker).
#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <functional>
#include <iterator>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

#include "itgm/detail/files.hpp"
#include "itgm/errors.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/mining/places.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

enum class ByteOrder { little, big };
// This machine's.
ByteOrder machine_order();

// Appends numbers to bytes.
class Packer {
public:
	Packer(std::string& out, ByteOrder order)
	    : out_(out), swap_(order != machine_order()) {}

	template <typename T>
	void put(T value) {
		const char* bytes = reinterpret_cast<const char*>(&value);
		if (swap_) {
			out_.append(std::make_reverse_iterator(bytes + sizeof value),
			            std::make_reverse_iterator(bytes));
		} else {
			out_.append(bytes, sizeof value);
		}
	}

private:
	std::string& out_;
	bool swap_;
};

// Takes numbers from bytes, which must be long enough.
class Unpacker {
public:
	Unpacker(std::string_view in, ByteOrder order)
	    : in_(in), swap_(order != machine_order()) {}

	template <typename T>
	T take() {
		std::array<char, sizeof(T)> bytes{};
		in_.copy(bytes.data(), bytes.size());
		in_.remove_prefix(bytes.size());
		if (swap_) {
			std::reverse(bytes.begin(), bytes.end());
		}
		T value;
		std::memcpy(&value, bytes.data(), bytes.size());
		return value;
	}

private:
	std::string_view in_;
	bool swap_;
};

// Each kind of record has a length in bytes, pack and unpack, and a key that the
// records of a file are sorted by.

// Where the instances of a pattern are in an instance file.
struct ListRecord {
	std::uint64_t id = 0;
	std::uint64_t count = 0;
	std::uint64_t position = 0;
	std::uint32_t per_instance = 0;
	std::uint32_t checksum = 0; // a CRC-32 of the list's bytes

	static constexpr std::size_t length = 32;
	void pack(Packer& out) const;
	static ListRecord unpack(Unpacker& in);
	std::uint64_t key() const {
		return id;
	}
};

// A pattern's scores, and where its graph is in patterns.itgm.
struct PatternRecord {
	static constexpr std::uint32_t optimal = 1;
	static constexpr std::uint32_t hidden = 2;

	std::uint64_t id = 0;
	std::uint64_t position = 0;
	std::uint64_t graph_length = 0;
	std::uint64_t num_instances = 0;
	double pattern_length = 0;
	double data_length = 0;
	std::uint32_t size = 0;
	std::uint32_t flags = 0;

	static constexpr std::size_t length = 56;
	void pack(Packer& out) const;
	static PatternRecord unpack(Unpacker& in);
	std::uint64_t key() const {
		return id;
	}
};

// A step of the extension graph: parent and child, or child and parent.
struct LinkRecord {
	std::uint64_t id = 0;
	std::uint64_t other = 0;

	static constexpr std::size_t length = 16;
	void pack(Packer& out) const;
	static LinkRecord unpack(Unpacker& in);
	std::pair<std::uint64_t, std::uint64_t> key() const {
		return {id, other};
	}
};

struct ImportanceRecord {
	std::uint64_t id = 0;
	double importance = 0;

	static constexpr std::size_t length = 16;
	void pack(Packer& out) const;
	static ImportanceRecord unpack(Unpacker& in);
	std::uint64_t key() const {
		return id;
	}
};

// How many graphs of a collection have a pattern.
struct SupportRecord {
	std::uint64_t id = 0;
	std::uint64_t graphs = 0;

	static constexpr std::size_t length = 16;
	void pack(Packer& out) const;
	static SupportRecord unpack(Unpacker& in);
	std::uint64_t key() const {
		return id;
	}
};

template <typename Record>
std::string pack_records(const std::vector<Record>& records, ByteOrder order) {
	std::string out;
	out.reserve(records.size() * Record::length);
	Packer packer(out, order);
	for (const Record& x : records) {
		x.pack(packer);
	}
	return out;
}

enum class FileKind { instances, patterns, children, parents, importances, supports };

inline constexpr std::uint64_t header_size = 40;

std::string file_header(FileKind kind, std::uint64_t run, ByteOrder order,
                        int width = 0, std::uint64_t count = 0,
                        std::uint64_t first = header_size);

// The bytes per instance number: 2 if every vertex and edge number of data fits, and 4
// otherwise.
int number_width(const Graph& data);

// Writes bytes to a file. A run on disk counts them on the way.
using Write = std::function<void(itgm::detail::File&, std::string_view)>;
void plain_write(itgm::detail::File& f, std::string_view data);

// -- reading ------------------------------------------------------------------------

// The header of a .bin file, and its bytes. Throws FormatError if it is damaged, is of
// another kind or belongs to another run.
class BinaryFile {
public:
	// length is how much of the file counts. It is given for a run that has not
	// finished: its header does not know the number of records yet, and there may be
	// unfinished work after them. run is the run number that the file must have.
	BinaryFile(const std::filesystem::path& path, FileKind kind,
	           std::size_t record_length, std::optional<std::uint64_t> run,
	           std::optional<std::uint64_t> length);
	virtual ~BinaryFile() = default;

	const std::filesystem::path& path() const {
		return file_.path();
	}
	ByteOrder order() const {
		return order_;
	}
	// The bytes per instance number.
	int width() const {
		return width_;
	}
	std::uint64_t run() const {
		return run_;
	}
	// How many records there are, and where they start.
	std::size_t size() const {
		return static_cast<std::size_t>(count_);
	}
	std::uint64_t first() const {
		return first_;
	}
	std::string bytes_at(std::uint64_t position, std::uint64_t length);
	// An error that names the file.
	FormatError error(const std::string& message) const;

private:
	itgm::detail::File file_;
	ByteOrder order_ = ByteOrder::little;
	int width_ = 0;
	std::uint64_t run_ = 0;
	std::uint64_t first_ = 0;
	std::uint64_t count_ = 0;
};

// The records of a .bin file, read when they are asked for.
template <typename Record>
class RecordFile : public BinaryFile {
public:
	RecordFile(const std::filesystem::path& path, FileKind kind,
	           std::optional<std::uint64_t> run = std::nullopt,
	           std::optional<std::uint64_t> length = std::nullopt)
	    : BinaryFile(path, kind, Record::length, run, length) {}

	Record operator[](std::size_t i) {
		return records(i, 1)[0];
	}
	// count records from record i.
	std::vector<Record> records(std::size_t i, std::size_t count) {
		const std::string bytes =
		    bytes_at(first() + i * Record::length, count * Record::length);
		Unpacker in(bytes, order());
		std::vector<Record> out;
		out.reserve(count);
		for (std::size_t k = 0; k < count; ++k) {
			out.push_back(Record::unpack(in));
		}
		return out;
	}
	std::vector<Record> records() {
		return records(0, size());
	}
	// Those of one pattern, by binary search.
	std::vector<Record> records_of(std::uint64_t id) {
		std::size_t low = 0;
		for (std::size_t high = size(); low < high;) {
			const std::size_t middle = low + (high - low) / 2;
			if ((*this)[middle].id < id) {
				low = middle + 1;
			} else {
				high = middle;
			}
		}
		std::vector<Record> out;
		for (; low < size(); ++low) {
			Record x = (*this)[low];
			if (x.id != id) {
				break;
			}
			out.push_back(x);
		}
		return out;
	}
	// The first of them.
	std::optional<Record> find(std::uint64_t id) {
		const auto found = records_of(id);
		return found.empty() ? std::nullopt : std::optional<Record>(found[0]);
	}
	// What is wrong with the order of the records, or "".
	std::string check() {
		const std::vector<Record> all = records();
		for (std::size_t i = 1; i < all.size(); ++i) {
			if (!(all[i - 1].key() < all[i].key())) {
				return error("is damaged: its records are not sorted").what();
			}
		}
		return "";
	}
};

// An instance file. Its records are the manifest.
class InstanceFile : public RecordFile<ListRecord> {
public:
	explicit InstanceFile(const std::filesystem::path& path,
	                      std::optional<std::uint64_t> run = std::nullopt)
	    : RecordFile(path, FileKind::instances, run) {}

	// The numbers of one list. Throws FormatError if its checksum is wrong.
	std::vector<int> numbers(const ListRecord& record);
};

// -- writing ------------------------------------------------------------------------

// Writes an instance file, one pattern after another. It can be read at the same time,
// so that a list just written can be loaded. A file that is not closed has no manifest.
class InstanceWriter {
public:
	InstanceWriter(const std::filesystem::path& path, std::uint64_t run, int width,
	               ByteOrder order = machine_order(), Write write = plain_write);

	const std::filesystem::path& path() const {
		return file_.path();
	}
	// Writes a pattern's instances, as RowPacker gives them.
	void add(std::uint64_t id, int per_instance, const std::vector<int>& numbers);
	bool has(std::uint64_t id) const {
		return records_.count(id) != 0;
	}
	// The numbers per instance and the numbers of a list written before.
	std::pair<int, std::vector<int>> load(std::uint64_t id);
	// Writes the manifest and the header, waits for the disk and closes the file.
	void close();

private:
	void put(std::string_view data);
	void align();

	itgm::detail::File file_;
	std::uint64_t run_;
	int width_;
	ByteOrder order_;
	Write write_;
	std::map<std::uint64_t, ListRecord> records_;
	std::uint64_t end_ = 0;
};

using Wanted = std::function<bool(std::uint64_t)>;

// Copies the lists of the wanted patterns. Only their positions change.
void copy_lists(InstanceFile& source, InstanceWriter& dest, const Wanted& wanted);

// Leaves the edges out of instance lists where the vertices tell them, and fills them
// in again.
//
// The edge of the data that plays a pattern edge has its vertices, direction and
// labels. Usually only one does. A list in which some instance has a choice between
// parallel edges keeps all its edges.
class RowPacker {
public:
	explicit RowPacker(std::shared_ptr<const Graph> data);

	// The numbers per instance, and the numbers.
	std::pair<int, std::vector<int>> pack(const Graph& pattern,
	                                      const InstanceList& instances) const;
	// The list that pack was given. Throws FormatError if the numbers do not fit the
	// data.
	InstanceList unpack(const Graph& pattern, int per_instance,
	                    std::vector<int> numbers) const;

private:
	struct EndsHash {
		std::size_t operator()(const Ends& ends) const;
	};

	const std::vector<int>& alike(const Ends& ends) const;
	std::uint64_t pair_key(int u, int v) const;

	std::shared_ptr<const Graph> data_;
	// The edges with the same ends, for each edge with one end or more than two.
	std::unordered_map<Ends, std::vector<int>, EndsHash> at_;
	// The same for edges with two ends: for each pair of roles, by the vertices.
	std::array<std::unordered_map<std::uint64_t, std::vector<int>>, 16> pairs_;
	bool parallel_ = false;
};

} // namespace itgm::mining

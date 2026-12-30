// Tests for cpp/src/itgm/mining/binary.cpp
#include <random>

#include "itgm/mining/binary.hpp"
#include "itgm/mining/extend.hpp"

#include "folder_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::error_of;
using itgm_test::has;
using itgm_test::TempFolder;
using itgm_test::write_file;

namespace {

struct List {
	std::uint64_t id;
	int per_instance;
	std::vector<int> numbers;
};

const std::vector<List> lists = {
    {3, 3, {3, 8, 12, 3, 8, 15, 3, 9, 20}}, {7, 1, {65535}}, {9, 2, {}}};

void write_lists(const std::filesystem::path& path, const std::vector<List>& items,
                 int width = 2, ByteOrder order = machine_order()) {
	InstanceWriter out(path, 5, width, order);
	for (const List& x : items) {
		out.add(x.id, x.per_instance, x.numbers);
	}
	out.close();
}

std::string bytes(const std::string& hex) {
	std::string out;
	for (std::size_t i = 0; i < hex.size(); i += 2) {
		out += static_cast<char>(std::stoi(hex.substr(i, 2), nullptr, 16));
	}
	return out;
}

} // namespace

TEST_CASE("every byte of a small file") {
	const TempFolder folder("layout");
	write_lists(folder / "x", {lists[0]}, 2, ByteOrder::little);
	CHECK(itgm::detail::read_file(folder / "x") ==
	      bytes("4954474d494e5354" // ITGMINST
	            "0403020101000200" // byte-order mark, version 1, 2-byte numbers
	            "0100000000000000" // 1 record,
	            "4000000000000000" // at position 64
	            "0500000000000000" // run number
	            "030008000c00030008000f00030009001400000000000000"
	            "030000000000000003000000000000002800000000000000"
	            "03000000947620bc"));
}

TEST_CASE("lists read back in either byte order") {
	const TempFolder folder("lists");
	for (ByteOrder order : {ByteOrder::little, ByteOrder::big}) {
		for (int width : {2, 4}) {
			write_lists(folder / "x", lists, width, order);
			InstanceFile f(folder / "x", 5);
			CHECK(f.order() == order);
			CHECK(f.width() == width);
			CHECK(f.run() == 5);
			CHECK(f.size() == 3);
			CHECK(f.check().empty());
			for (const List& x : lists) {
				const auto record = f.find(x.id);
				REQUIRE(record);
				CHECK(record->position % 8 == 0);
				CHECK(static_cast<int>(record->per_instance) == x.per_instance);
				CHECK(f.numbers(*record) == x.numbers);
			}
			CHECK_FALSE(f.find(4));
			CHECK_FALSE(f.find(10));
			InstanceWriter copy(folder / "copy", 5, width, order);
			copy_lists(f, copy, [](std::uint64_t id) { return id != 3; });
			copy.close();
			InstanceFile again(folder / "copy", 5);
			CHECK(again.size() == 2);
			CHECK(again.numbers(again[0]) == lists[1].numbers);
		}
	}
}

TEST_CASE("a list can be loaded while the file grows") {
	const TempFolder folder("growing");
	InstanceWriter out(folder / "x", 1, 2);
	for (const List& x : lists) {
		CHECK_FALSE(out.has(x.id));
		out.add(x.id, x.per_instance, x.numbers);
		for (const List& y : lists) {
			if (y.id <= x.id) {
				CHECK(out.load(y.id) == std::pair(y.per_instance, y.numbers));
			}
		}
	}
	out.close();
}

TEST_CASE("searching records") {
	const TempFolder folder("records");
	const std::uint64_t far = std::uint64_t{1} << 40;
	const std::vector<LinkRecord> links = {{0, 1}, {0, 5}, {2, 3},
	                                       {2, 4}, {2, 5}, {far, 7}};
	for (ByteOrder order : {ByteOrder::little, ByteOrder::big}) {
		write_file(folder / "x", file_header(FileKind::children, 1, order, 0, 6) +
		                             pack_records(links, order));
		RecordFile<LinkRecord> f(folder / "x", FileKind::children, 1);
		CHECK(f.size() == 6);
		CHECK(f[1].other == 5);
		CHECK(f.records_of(2).size() == 3);
		CHECK(f.records_of(2)[2].other == 5);
		CHECK(f.records_of(far).size() == 1);
		CHECK(f.records_of(1).empty());
		CHECK(f.check().empty());
		// A file that still grows: its header knows nothing yet.
		write_file(folder / "x", file_header(FileKind::children, 1, order) +
		                             pack_records(links, order) + "unfinished");
		CHECK(RecordFile<LinkRecord>(folder / "x", FileKind::children, 1, 40 + 16 * 4)
		          .size() == 4);
		CHECK(has(error_of([&] {
			          RecordFile<LinkRecord>(folder / "x", FileKind::children, 1, 1000);
		          }),
		          "ends before its last record"));
	}
	write_file(folder / "x",
	           file_header(FileKind::parents, 1, machine_order(), 0, 2) +
	               pack_records<LinkRecord>({{2, 1}, {1, 0}}, machine_order()));
	CHECK(
	    has(error_of([&] { RecordFile<LinkRecord>(folder / "x", FileKind::children); }),
		    "is not an ITGM file of the kind ITGMCHLD"));
	CHECK(has(RecordFile<LinkRecord>(folder / "x", FileKind::parents).check(),
	          "not sorted"));
}

TEST_CASE("scores and importances read back") {
	for (ByteOrder order : {ByteOrder::little, ByteOrder::big}) {
		std::string data =
		    pack_records<PatternRecord>({{1, 2, 3, 4, 5.5, -6.25, 7, 3}}, order);
		CHECK(data.size() == PatternRecord::length);
		Unpacker in(data, order);
		const PatternRecord x = PatternRecord::unpack(in);
		CHECK(std::vector<std::uint64_t>{x.id, x.position, x.graph_length,
		                                 x.num_instances, x.size, x.flags} ==
		      std::vector<std::uint64_t>{1, 2, 3, 4, 7, 3});
		CHECK(x.pattern_length == 5.5);
		CHECK(x.data_length == -6.25);
		data = pack_records<ImportanceRecord>({{8, 0.1}}, order);
		Unpacker more(data, order);
		CHECK(ImportanceRecord::unpack(more).importance == 0.1);
	}
}

TEST_CASE("damaged files") {
	const TempFolder folder("damaged");
	const auto path = folder / "x";
	write_lists(path, lists, 2, ByteOrder::little);
	const std::string whole = itgm::detail::read_file(path);
	const auto damaged = [&](std::size_t at, const std::string& bytes) {
		std::string data = whole;
		write_file(path, data.replace(at, bytes.size(), bytes));
		return error_of([&] { InstanceFile(path, 5); });
	};
	const std::string zeros(2, '\0');
	CHECK(has(damaged(0, "X"), "is not an ITGM file of the kind ITGMINST"));
	CHECK(has(damaged(8, zeros), "its byte-order mark is wrong"));
	CHECK(has(damaged(12, "\x02"), "has format version 2, but this version"));
	CHECK(has(damaged(14, "\x03"), "it has 3-byte instance numbers"));
	CHECK(has(damaged(20, "\x01"), "ends before its last record"));
	CHECK(has(damaged(24, std::string(8, '\xff')), "ends before its last record"));
	CHECK(has(damaged(32, "\x07"), "belongs to another run (0000000000000007, not "
	                               "0000000000000005)"));
	for (std::size_t length : {0U, 20U, 39U}) {
		write_file(path, whole.substr(0, length));
		CHECK(has(error_of([&] { InstanceFile f(path); }), "ends inside its header"));
	}
	write_file(path, whole.substr(0, whole.size() - 1));
	CHECK(has(error_of([&] { InstanceFile f(path); }), "ends before its last record"));

	CHECK(damaged(42, "\xff") == "no error"); // the lists are checked when read
	InstanceFile f(path);
	ListRecord record = *f.find(3);
	CHECK(has(error_of([&] { f.numbers(record); }),
	          "the instances of pattern 3 do not match their checksum"));
	CHECK(f.numbers(*f.find(7)) == std::vector<int>{65535});
	record.count = 1000;
	CHECK(has(error_of([&] { f.numbers(record); }), "of pattern 3 is too long"));
	record.count = ~std::uint64_t{0};
	CHECK(has(error_of([&] { f.numbers(record); }), "of pattern 3 is too long"));
}

TEST_CASE("the width of the numbers") {
	CHECK(number_width(Graph(1 << 16)) == 2);
	CHECK(number_width(Graph((1 << 16) + 1)) == 4);
}

TEST_CASE("edges are filled in again") {
	const auto file = itgm_test::load_vectors("mining/searches.json");
	for (const auto& c : file.at("cases")) {
		const auto data = itgm_test::shared(itgm_test::graph_from(c.at("data")));
		const RowPacker packer(data);
		for (const auto& p : c.at("patterns")) {
			const Graph pattern = itgm_test::graph_from(p.at("graph"));
			std::vector<int> numbers;
			for (const auto& x : itgm_test::instances_from(p.at("instances"))) {
				numbers.insert(numbers.end(), x.vertices.begin(), x.vertices.end());
				numbers.insert(numbers.end(), x.edges.begin(), x.edges.end());
			}
			const InstanceList list(pattern.num_vertices(),
			                        static_cast<int>(pattern.num_edges()), numbers);
			const auto [per_instance, packed] = packer.pack(pattern, list);
			CHECK(packer.unpack(pattern, per_instance, packed).numbers() == numbers);
			if (!data->minimal_type().multi) {
				CHECK(per_instance == pattern.num_vertices());
			}
		}
	}
}

TEST_CASE("edges are kept only for a choice") {
	const auto per_instance = [](const std::string& edges) {
		const Extender x(itgm_test::shared(
		    itgm_test::graph_from("itgm graph 1\ngraph 2\n" + edges)));
		const auto data = itgm_test::graph_from("itgm graph 1\ngraph 2\n" + edges);
		std::vector<int> out;
		for (const Found& found : x.single_edges()) {
			out.push_back(RowPacker(itgm_test::shared(data))
			                  .pack(*found.graph, *found.instances)
			                  .first);
		}
		return out;
	};
	CHECK(per_instance("u 0 1 : 0\nu 0 1 : 1\n") == std::vector<int>{2, 2});
	CHECK(per_instance("u 0 1\nu 0 1\n") == std::vector<int>{3});
	CHECK(per_instance("d 0 -> 1\nd 1 -> 0\n") == std::vector<int>{2});
}

TEST_CASE("instances that cannot be") {
	const RowPacker packer(itgm_test::shared(itgm_test::cycle(4)));
	const Graph triangle = itgm_test::cycle(3);
	const auto error = [&](int per_instance, std::vector<int> numbers) {
		return error_of([&] { packer.unpack(triangle, per_instance, numbers); });
	};
	CHECK(error(3, {0, 1, 2}) == "an instance uses an edge that the data lacks");
	CHECK(error(4, {0, 1, 2, 3}) == "an instance of a pattern with 3 vertices and 3 "
	                                "edges cannot have 4 numbers");
	CHECK(error(3, {0, 1, 4}) == "an instance uses a vertex that the data lacks");
	CHECK(error(3, {0, -1, 2}) == "an instance uses a vertex that the data lacks");
	CHECK(error(6, {0, 1, 2, 0, 1, 4}) ==
	      "an instance uses an edge that the data lacks");
}

// Tests for cpp/src/itgm/detail/files.cpp
#include "itgm/detail/files.hpp"

#include "folder_support.hpp"

using namespace itgm::detail;
using itgm::FileError;
using itgm_test::TempFolder;

namespace {

// The file and the reason of the FileError that call throws.
template <typename Call>
std::pair<std::string, std::string> file_error(Call call) {
	try {
		call();
	} catch (const FileError& e) {
		return {e.filename(), e.what()};
	}
	return {"", "no error"};
}

} // namespace

TEST_CASE("writing, reading and changing a file") {
	const TempFolder folder("files");
	const auto path = folder / "x";
	{
		File f(path, File::Open::create);
		f.write("hello world");
		f.seek(6);
		CHECK(f.read(3) == "wor");
		f.seek_end();
		f.write("!");
		f.sync();
		CHECK(f.size() == 12);
		f.close();
		f.close(); // nothing more to do
	}
	{
		File f(path, File::Open::append);
		f.write("?");
	}
	CHECK(read_file(path) == "hello world!?");
	CHECK(size_of_file(path) == 13);
	truncate_file(path, 5);
	{
		File f(path, File::Open::read);
		CHECK(f.read(100) == "hello");
		CHECK(f.read(100).empty());
	}
	itgm_test::write_file(folder / "y", "new");
	replace_file(folder / "y", path);
	sync_folder(folder / "");
	CHECK(itgm_test::contents(folder / "") == itgm_test::Contents{{"x", "new"}});
	remove_file(path);
	CHECK(list_folder(folder / "").empty());
	make_folder(folder / "a" / "b");
	CHECK(list_folder(folder / "a").size() == 1);
	CHECK(free_space(folder / "") > 0);
}

TEST_CASE("what cannot be done names the file and says why") {
	const TempFolder folder("no_files");
	const auto path = folder / "missing";
	const std::pair<std::string, std::string> expected = {path.string(),
	                                                      "No such file or directory"};
	CHECK(file_error([&] { File(path, File::Open::read); }) == expected);
	CHECK(file_error([&] { read_file(path); }) == expected);
	CHECK(file_error([&] { remove_file(path); }) == expected);
	CHECK(file_error([&] { truncate_file(path, 1); }) == expected);
	CHECK(file_error([&] { replace_file(path, folder / "y"); }) == expected);
	CHECK(file_error([&] { list_folder(path); }).first == path.string());
	CHECK(file_error([&] { free_space(path); }).first == path.string());
}

TEST_CASE("the hooks for the tests") {
	const TempFolder folder("hooks");
	const itgm_test::HookGuard guard;
	std::vector<std::string> changes;
	file_hooks().before_change = [&](const std::filesystem::path& path) {
		changes.push_back(path.filename().string());
	};
	file_hooks().free_space = [] { return std::uint64_t{7}; };
	File f(folder / "x", File::Open::create);
	f.write("1");
	f.sync();
	f.close();
	replace_file(folder / "x", folder / "y");
	remove_file(folder / "y");
	CHECK(changes == std::vector<std::string>{"x", "x", "y", "y"});
	CHECK(free_space(folder / "") == 7);
}

TEST_CASE("plain paths") {
	const auto plain = [](const std::string& path) {
		return plain_path(path).generic_string();
	};
	CHECK(plain("a/b") == "a/b");
	CHECK(plain("./a//b/") == "a/b");
	CHECK(plain("../a/.") == "../a");
	CHECK(plain("/a/b/") == "/a/b");
	CHECK(plain("") == ".");
	CHECK(plain("./") == ".");
}

// itgm/detail/files.hpp -- files of bytes, and changes to folders that survive a crash
// (not public API). Every function throws FileError if the system refuses.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <functional>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace itgm::detail {

// An open file. It is closed when the object dies.
class File {
public:
	enum class Open {
		read,
		create, // empties the file; it can be read too
		append,
	};

	File(std::filesystem::path path, Open how);

	const std::filesystem::path& path() const {
		return path_;
	}
	// How long the file is on the disk. What write was given may not be there yet.
	std::uint64_t size() const;
	void seek(std::uint64_t position);
	void seek_end();
	// At most length bytes; fewer at the end of the file.
	std::string read(std::size_t length);
	void write(std::string_view data);
	// Waits until the disk has everything written.
	void sync();
	// Closes the file, and reports what the destructor would not: that the last bytes
	// could not be written.
	void close();

private:
	struct Close {
		void operator()(std::FILE* f) const {
			std::fclose(f);
		}
	};
	void require(bool ok) const;

	std::filesystem::path path_;
	std::unique_ptr<std::FILE, Close> file_;
};

// path as Python's str(Path(path)) writes it: "./a//b/" becomes "a/b".
std::filesystem::path plain_path(const std::filesystem::path& path);

// The files in a folder, in any order.
std::vector<std::filesystem::path> list_folder(const std::filesystem::path& folder);
// The bytes in a file.
std::uint64_t size_of_file(const std::filesystem::path& path);
std::string read_file(const std::filesystem::path& path);
// The free bytes on the disk that has path.
std::uint64_t free_space(const std::filesystem::path& path);
void make_folder(const std::filesystem::path& path);
// Puts from in the place of to, in one step.
void replace_file(const std::filesystem::path& from, const std::filesystem::path& to);
void remove_file(const std::filesystem::path& path);
// Cuts off what comes after the first length bytes.
void truncate_file(const std::filesystem::path& path, std::uint64_t length);
// Waits until the disk has the names of the files in a folder.
void sync_folder(const std::filesystem::path& folder);

// Lets the tests cut the power or fill the disk. Empty functions do nothing.
struct FileHooks {
	// Called before each write, sync, replacement, removal and truncation.
	std::function<void(const std::filesystem::path&)> before_change;
	// Takes the place of free_space.
	std::function<std::uint64_t()> free_space;
};
FileHooks& file_hooks();

} // namespace itgm::detail

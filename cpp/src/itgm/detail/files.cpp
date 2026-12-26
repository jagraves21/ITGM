// strerror gives the same messages as Python; MSVC would prefer strerror_s.
#if defined(_MSC_VER) && !defined(_CRT_SECURE_NO_WARNINGS)
#define _CRT_SECURE_NO_WARNINGS
#endif

#include "itgm/detail/files.hpp"

#include <cerrno>
#include <cstring>
#include <system_error>

#ifdef _WIN32
#include <io.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif

#include "itgm/errors.hpp"

namespace itgm::detail {

namespace fs = std::filesystem;

namespace {

[[noreturn]] void fail(const fs::path& path, int e = errno) {
	throw FileError(path.string(),
	                e == 0 ? "the file cannot be used" : std::string(std::strerror(e)));
}

void require(const fs::path& path, const std::error_code& error) {
	if (error) {
		// Visual C++ words the messages of the generic category in its own way.
		const std::error_condition condition = error.default_error_condition();
		if (condition.category() == std::generic_category()) {
			fail(path, condition.value());
		}
		throw FileError(path.string(), condition.message());
	}
}

void before_change(const fs::path& path) {
	if (const auto& hook = file_hooks().before_change) {
		hook(path);
	}
}

std::FILE* open(const fs::path& path, File::Open how) {
	errno = 0;
#ifdef _WIN32
	const wchar_t* mode = how == File::Open::read     ? L"rb"
	                      : how == File::Open::create ? L"w+b"
	                                                  : L"ab";
	return _wfopen(path.c_str(), mode);
#else
	const char* mode = how == File::Open::read     ? "rb"
	                   : how == File::Open::create ? "w+b"
	                                               : "ab";
	return std::fopen(path.c_str(), mode);
#endif
}

int seek_to(std::FILE* f, std::uint64_t position, int from) {
#ifdef _WIN32
	return _fseeki64(f, static_cast<long long>(position), from);
#else
	return fseeko(f, static_cast<off_t>(position), from);
#endif
}

} // namespace

FileHooks& file_hooks() {
	static FileHooks hooks;
	return hooks;
}

// -- files --------------------------------------------------------------------------

File::File(fs::path path, Open how) : path_(std::move(path)), file_(open(path_, how)) {
	require(file_ != nullptr);
}

void File::require(bool ok) const {
	if (!ok) {
		fail(path_);
	}
}

std::uint64_t File::size() const {
	return size_of_file(path_);
}

void File::seek(std::uint64_t position) {
	require(seek_to(file_.get(), position, SEEK_SET) == 0);
}

void File::seek_end() {
	require(seek_to(file_.get(), 0, SEEK_END) == 0);
}

std::string File::read(std::size_t length) {
	std::string out(length, '\0');
	const std::size_t got = std::fread(out.data(), 1, length, file_.get());
	require(got == length || !std::ferror(file_.get()));
	out.resize(got);
	return out;
}

void File::write(std::string_view data) {
	before_change(path_);
	require(std::fwrite(data.data(), 1, data.size(), file_.get()) == data.size());
}

void File::sync() {
	before_change(path_);
	require(std::fflush(file_.get()) == 0);
#ifdef _WIN32
	require(_commit(_fileno(file_.get())) == 0);
#else
	require(fsync(fileno(file_.get())) == 0);
#endif
}

void File::close() {
	if (file_) {
		require(std::fclose(file_.release()) == 0);
	}
}

// -- folders ------------------------------------------------------------------------

fs::path plain_path(const fs::path& path) {
	fs::path out;
	for (const fs::path& part : path) {
		if (!part.empty() && part != ".") {
			out /= part;
		}
	}
	return out.empty() ? fs::path(".") : out.make_preferred();
}

std::vector<fs::path> list_folder(const fs::path& folder) {
	std::error_code error;
	std::vector<fs::path> out;
	fs::directory_iterator it(folder, error);
	require(folder, error);
	while (it != fs::directory_iterator()) {
		out.push_back(it->path());
		it.increment(error);
		require(folder, error);
	}
	return out;
}

std::uint64_t size_of_file(const fs::path& path) {
	std::error_code error;
	const auto size = fs::file_size(path, error);
	require(path, error);
	return size;
}

std::string read_file(const fs::path& path) {
	const std::uint64_t size = size_of_file(path);
	return File(path, File::Open::read).read(static_cast<std::size_t>(size));
}

std::uint64_t free_space(const fs::path& path) {
	if (const auto& hook = file_hooks().free_space) {
		return hook();
	}
	std::error_code error;
	const auto space = fs::space(path, error);
	require(path, error);
	return space.available;
}

void make_folder(const fs::path& path) {
	std::error_code error;
	fs::create_directories(path, error);
	require(path, error);
}

void replace_file(const fs::path& from, const fs::path& to) {
	before_change(to);
	std::error_code error;
	fs::rename(from, to, error);
	require(from, error);
}

void remove_file(const fs::path& path) {
	before_change(path);
	std::error_code error;
	if (!fs::remove(path, error) && !error) {
		error = std::make_error_code(std::errc::no_such_file_or_directory);
	}
	require(path, error);
}

void truncate_file(const fs::path& path, std::uint64_t length) {
	before_change(path);
	std::error_code error;
	fs::resize_file(path, length, error);
	require(path, error);
}

void sync_folder(const fs::path& folder) {
	before_change(folder);
#ifndef _WIN32
	errno = 0;
	const int fd = ::open(folder.c_str(), O_RDONLY);
	if (fd < 0) {
		fail(folder);
	}
	const bool ok = fsync(fd) == 0;
	const int e = errno;
	::close(fd);
	if (!ok) {
		errno = e;
		fail(folder);
	}
#endif
}

} // namespace itgm::detail

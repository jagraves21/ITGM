#include "itgm/mining/detail/values.hpp"

#include <cstdlib>
#include <limits>
#include <utility>

#include "itgm/detail/text.hpp"

namespace itgm::mining::detail {

namespace files = itgm::detail;

Values::Values(std::filesystem::path path, const Lines& lines)
    : path_(std::move(path)) {
	for (const auto& [key, value] : lines) {
		values_[key] = value;
	}
}

const std::string& Values::text(const std::string& key) const {
	const auto it = values_.find(key);
	if (it == values_.end()) {
		throw damaged("it has no " + key);
	}
	return it->second;
}

FormatError Values::damaged(const std::string& how) const {
	return FormatError(path_.string() + " is damaged: " + how);
}

FormatError Values::not_a_number(const std::string& text) const {
	return damaged(files::py_repr(text) + " is not a number that belongs there");
}

std::uint64_t Values::number(const std::string& text, int base) const {
	const std::string known =
	    std::string("0123456789abcdef").substr(0, static_cast<std::size_t>(base));
	// The largest number has 20 digits, or 16 in base 16.
	if (text.empty() || text.size() > (base == 16 ? 16 : 20) ||
	    text.find_first_not_of(known) != std::string::npos) {
		throw not_a_number(text);
	}
	try {
		return std::stoull(text, nullptr, base);
	} catch (const std::out_of_range&) {
		throw not_a_number(text);
	}
}

int Values::small(const std::string& text) const {
	const std::uint64_t x = number(text);
	if (x > static_cast<std::uint64_t>(std::numeric_limits<int>::max())) {
		throw not_a_number(text);
	}
	return static_cast<int>(x);
}

double Values::real(const std::string& text) const {
	char* end = nullptr;
	const double x = std::strtod(text.c_str(), &end);
	if (text.empty() || *end != '\0') {
		throw not_a_number(text);
	}
	return x;
}

std::vector<int> Values::ints(const std::string& text) const {
	std::vector<int> out;
	for (const std::string& x : files::split_ws(text)) {
		out.push_back(small(x));
	}
	return out;
}

std::vector<std::string> split_at(const std::string& text,
                                  const std::string& separator) {
	std::vector<std::string> out;
	std::size_t start = 0;
	for (std::size_t end = 0; (end = text.find(separator, start)) != std::string::npos;
	     start = end + separator.size()) {
		out.push_back(text.substr(start, end - start));
	}
	out.push_back(text.substr(start));
	return out;
}

} // namespace itgm::mining::detail

// itgm/mining/detail/values.hpp -- the values in the text files of a results folder
// (not public API).
#pragma once

#include <cstdint>
#include <filesystem>
#include <map>
#include <string>
#include <vector>

#include "itgm/errors.hpp"
#include "itgm/mining/detail/folder.hpp"

namespace itgm::mining::detail {

// Reads the values of run.txt, checkpoint.txt or search.txt. Its errors name the file.
class Values {
public:
	Values(std::filesystem::path path, const Lines& lines);

	const std::map<std::string, std::string>& all() const {
		return values_;
	}
	// The last value with this key.
	const std::string& text(const std::string& key) const;
	FormatError damaged(const std::string& how) const;

	std::uint64_t number(const std::string& text, int base = 10) const;
	int small(const std::string& text) const;
	double real(const std::string& text) const;
	std::vector<int> ints(const std::string& text) const;

private:
	FormatError not_a_number(const std::string& text) const;

	std::filesystem::path path_;
	std::map<std::string, std::string> values_;
};

// The parts of text between separators.
std::vector<std::string> split_at(const std::string& text,
                                  const std::string& separator);

} // namespace itgm::mining::detail

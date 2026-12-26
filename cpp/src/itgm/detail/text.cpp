#include "itgm/detail/text.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace itgm::detail {

std::string py_repr(std::string_view text) {
	const bool has_single = text.find('\'') != std::string_view::npos;
	const bool has_double = text.find('"') != std::string_view::npos;
	const char quote = has_single && !has_double ? '"' : '\'';
	std::string out(1, quote);
	for (char ch : text) {
		const auto c = static_cast<unsigned char>(ch);
		if (ch == quote || ch == '\\') {
			out += '\\';
			out += ch;
		} else if (ch == '\n') {
			out += "\\n";
		} else if (ch == '\r') {
			out += "\\r";
		} else if (ch == '\t') {
			out += "\\t";
		} else if (c < 0x20 || c == 0x7f) {
			char buf[5];
			std::snprintf(buf, sizeof buf, "\\x%02x", c);
			out += buf;
		} else {
			out += ch;
		}
	}
	out += quote;
	return out;
}

std::string set_repr(const std::vector<int>& items) {
	if (items.empty()) {
		return "set()";
	}
	return "{" + join_ints(items, ", ") + "}";
}

std::string join(const std::vector<std::string>& items, std::string_view sep) {
	std::string out;
	for (std::size_t i = 0; i < items.size(); ++i) {
		if (i) {
			out += sep;
		}
		out += items[i];
	}
	return out;
}

std::string join_ints(const std::vector<int>& items, std::string_view sep) {
	std::string out;
	for (std::size_t i = 0; i < items.size(); ++i) {
		if (i) {
			out += sep;
		}
		out += std::to_string(items[i]);
	}
	return out;
}

bool is_space(char c) {
	return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\f' || c == '\v' ||
	       c == '\x1c' || c == '\x1d' || c == '\x1e' || c == '\x1f';
}

std::vector<std::string> split_ws(std::string_view text) {
	std::vector<std::string> out;
	std::size_t i = 0;
	while (i < text.size()) {
		while (i < text.size() && is_space(text[i])) {
			++i;
		}
		std::size_t j = i;
		while (j < text.size() && !is_space(text[j])) {
			++j;
		}
		if (j > i) {
			out.emplace_back(text.substr(i, j - i));
		}
		i = j;
	}
	return out;
}

std::string_view strip(std::string_view text) {
	std::size_t a = 0;
	std::size_t b = text.size();
	while (a < b && is_space(text[a])) {
		++a;
	}
	while (b > a && is_space(text[b - 1])) {
		--b;
	}
	return text.substr(a, b - a);
}

bool is_digits(std::string_view text) {
	if (text.empty()) {
		return false;
	}
	for (char c : text) {
		if (c < '0' || c > '9') {
			return false;
		}
	}
	return true;
}

std::string replace_all(std::string text, std::string_view from, std::string_view to) {
	if (from.empty()) {
		return text;
	}
	std::size_t pos = 0;
	while ((pos = text.find(from, pos)) != std::string::npos) {
		text.replace(pos, from.size(), to);
		pos += to.size();
	}
	return text;
}

std::string format_fixed(double x, int places) {
	int size = std::snprintf(nullptr, 0, "%.*f", places, x);
	std::string out(static_cast<std::size_t>(size) + 1, '\0');
	std::snprintf(out.data(), out.size(), "%.*f", places, x);
	out.resize(static_cast<std::size_t>(size));
	return out;
}

std::string float_repr(double x) {
	if (std::isnan(x)) {
		return "nan";
	}
	if (std::isinf(x)) {
		return x > 0 ? "inf" : "-inf";
	}
	char text[32];
	for (int places = 0; places < 17; ++places) {
		std::snprintf(text, sizeof text, "%.*e", places, x);
		if (std::strtod(text, nullptr) == x) {
			break;
		}
	}
	// text is like -1.25e+07
	const std::string all = text;
	const std::size_t e = all.find('e');
	const int exponent = std::atoi(all.c_str() + e + 1);
	const std::string sign = all[0] == '-' ? "-" : "";
	if (exponent < -4 || exponent >= 16) {
		return all;
	}
	std::string digits = replace_all(all.substr(sign.size(), e - sign.size()), ".", "");
	if (exponent < 0) {
		return sign + "0." + std::string(static_cast<std::size_t>(-exponent - 1), '0') +
		       digits;
	}
	const auto whole = static_cast<std::size_t>(exponent) + 1;
	if (digits.size() <= whole) {
		digits.append(whole + 1 - digits.size(), '0');
	}
	return sign + digits.substr(0, whole) + "." + digits.substr(whole);
}

std::string hex(std::uint64_t value) {
	std::string out;
	for (int shift = 60; shift >= 0; shift -= 4) {
		out += "0123456789abcdef"[(value >> shift) & 0xF];
	}
	return out;
}

std::string with_commas(std::uint64_t value) {
	std::string out = std::to_string(value);
	for (int i = static_cast<int>(out.size()) - 3; i > 0; i -= 3) {
		out.insert(static_cast<std::size_t>(i), ",");
	}
	return out;
}

} // namespace itgm::detail

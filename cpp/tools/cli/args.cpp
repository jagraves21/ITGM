#include "cli/args.hpp"

#include <algorithm>
#include <set>

#include "itgm/detail/text.hpp"

namespace itgm::cli {

using detail::py_repr;

bool Args::flag(const std::string& dest) const {
	auto it = flags.find(dest);
	return it != flags.end() && it->second;
}

std::optional<std::string> Args::get(const std::string& dest) const {
	auto it = values.find(dest);
	if (it == values.end()) {
		return std::nullopt;
	}
	return it->second;
}

const std::vector<std::string>& Args::list(const std::string& dest) const {
	static const std::vector<std::string> empty;
	auto it = lists.find(dest);
	return it == lists.end() ? empty : it->second;
}

void Parser::add(Option option) {
	options_.push_back(std::move(option));
}

void Parser::add(Positional positional) {
	positionals_.push_back(std::move(positional));
}

void Parser::exclusive(const std::string& a, const std::string& b) {
	exclusive_.emplace_back(a, b);
}

void Parser::describe_group(const std::string& group, const std::string& text) {
	groups_.emplace_back(group, text);
}

const Option* Parser::find_long(const std::string& name) const {
	std::vector<const Option*> matches;
	for (const auto& o : options_) {
		for (const auto& n : o.names) {
			if (n == name) {
				return &o;
			}
		}
	}
	if (name.rfind("--", 0) != 0) {
		return nullptr;
	}
	std::vector<std::string> names;
	for (const auto& o : options_) {
		for (const auto& n : o.names) {
			if (n.rfind("--", 0) == 0 && n.rfind(name, 0) == 0) {
				matches.push_back(&o);
				names.push_back(n);
			}
		}
	}
	if (matches.size() > 1) {
		throw UsageError("ambiguous option: " + name + " could match " +
		                 detail::join(names, ", "));
	}
	return matches.empty() ? nullptr : matches.front();
}

namespace {

bool looks_negative_number(const std::string& s) {
	if (s.size() < 2 || s[0] != '-') {
		return false;
	}
	bool digit = false;
	for (std::size_t i = 1; i < s.size(); ++i) {
		if (s[i] >= '0' && s[i] <= '9') {
			digit = true;
		} else if (s[i] != '.') {
			return false;
		}
	}
	return digit;
}

bool is_option_like(const std::string& s) {
	return s.size() > 1 && s[0] == '-' && !looks_negative_number(s);
}

std::string display_name(const Option& o) {
	return detail::join(o.names, "/");
}

} // namespace

Args Parser::parse(const std::vector<std::string>& args, std::ostream& out) const {
	Args result;
	std::vector<std::string> positional;
	std::vector<std::string> extras;
	std::set<std::string> seen;
	bool only_positional = false;
	for (std::size_t i = 0; i < args.size(); ++i) {
		const std::string& a = args[i];
		if (only_positional || !is_option_like(a)) {
			positional.push_back(a);
			continue;
		}
		if (a == "--") {
			only_positional = true;
			continue;
		}
		if (a == "-h" || a == "--help") {
			out << help();
			throw EarlyExit{};
		}
		std::string name = a;
		std::optional<std::string> inline_value;
		const auto eq = a.find('=');
		if (a.rfind("--", 0) == 0 && eq != std::string::npos) {
			name = a.substr(0, eq);
			inline_value = a.substr(eq + 1);
		}
		const Option* o = find_long(name);
		if (!o) {
			extras.push_back(a);
			continue;
		}
		const std::string shown = display_name(*o);
		for (const auto& [x, y] : exclusive_) {
			const std::string other = o->dest == x ? y : (o->dest == y ? x : "");
			if (!other.empty() && seen.count(other)) {
				const Option* p = nullptr;
				for (const auto& opt : options_) {
					if (opt.dest == other) {
						p = &opt;
					}
				}
				throw UsageError("argument " + shown + ": not allowed with argument " +
				                 (p ? display_name(*p) : other));
			}
		}
		seen.insert(o->dest);
		if (o->flag) {
			if (inline_value) {
				throw UsageError("argument " + shown + ": ignored explicit argument " +
				                 py_repr(*inline_value));
			}
			result.flags[o->dest] = true;
			continue;
		}
		std::string value;
		if (inline_value) {
			value = *inline_value;
		} else if (i + 1 < args.size() && !is_option_like(args[i + 1])) {
			value = args[++i];
		} else {
			throw UsageError("argument " + shown + ": expected one argument");
		}
		if (!o->choices.empty() && std::find(o->choices.begin(), o->choices.end(),
		                                     value) == o->choices.end()) {
			std::vector<std::string> quoted;
			for (const auto& c : o->choices) {
				quoted.push_back(py_repr(c));
			}
			throw UsageError("argument " + shown +
			                 ": invalid choice: " + py_repr(value) + " (choose from " +
			                 detail::join(quoted, ", ") + ")");
		}
		if (o->check) {
			try {
				value = o->check(value);
			} catch (const UsageError& exc) {
				throw UsageError("argument " + shown + ": " + exc.what());
			}
		}
		if (o->repeat) {
			result.lists[o->dest].push_back(value);
		} else {
			result.values[o->dest] = value;
		}
	}

	std::size_t p = 0;
	std::vector<std::string> missing;
	for (const auto& pos : positionals_) {
		if (pos.many) {
			std::vector<std::string> rest(positional.begin() + static_cast<long>(p),
			                              positional.end());
			result.lists[pos.dest] = rest;
			p = positional.size();
		} else if (p < positional.size()) {
			std::string value = positional[p++];
			if (pos.check) {
				try {
					value = pos.check(value);
				} catch (const UsageError& exc) {
					throw UsageError("argument " + pos.metavar + ": " + exc.what());
				}
			}
			result.values[pos.dest] = value;
		} else if (!pos.optional) {
			missing.push_back(pos.metavar);
		}
	}
	for (std::size_t i = p; i < positional.size(); ++i) {
		extras.push_back(positional[i]);
	}
	for (const auto& o : options_) {
		if (o.required && !result.values.count(o.dest)) {
			missing.push_back(display_name(o));
		}
	}
	if (!missing.empty()) {
		throw UsageError("the following arguments are required: " +
		                 detail::join(missing, ", "));
	}
	if (!extras.empty()) {
		throw UsageError("unrecognized arguments: " + detail::join(extras, " "));
	}
	for (const auto& o : options_) {
		if (!o.flag && o.default_value && !result.values.count(o.dest)) {
			result.values[o.dest] = *o.default_value;
		}
	}
	return result;
}

namespace {

std::string value_text(const Option& o) {
	if (!o.metavar.empty()) {
		return o.metavar;
	}
	if (!o.choices.empty()) {
		return "{" + detail::join(o.choices, ",") + "}";
	}
	std::string d = o.dest;
	std::transform(d.begin(), d.end(), d.begin(),
	               [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
	return d;
}

std::string invocation(const Option& o) {
	std::vector<std::string> parts;
	for (const auto& n : o.names) {
		parts.push_back(o.flag ? n : n + " " + value_text(o));
	}
	return detail::join(parts, ", ");
}

} // namespace

std::string Parser::usage() const {
	std::string u = "usage: " + prog_ + " [-h]";
	for (const auto& o : options_) {
		std::string item = o.names.back();
		if (!o.flag) {
			item += " " + value_text(o);
		}
		u += o.required ? " " + item : " [" + item + "]";
	}
	for (const auto& p : positionals_) {
		u += p.many       ? " [" + p.metavar + " ...]"
		     : p.optional ? " [" + p.metavar + "]"
		                  : " " + p.metavar;
	}
	return u + "\n";
}

std::string Parser::help() const {
	std::string h = usage() + "\n" + description_;
	if (!description_.empty() && description_.back() != '\n') {
		h += "\n";
	}
	auto line = [](const std::string& left, const std::string& text) {
		std::string l = "  " + left;
		if (l.size() < 24) {
			l.append(24 - l.size(), ' ');
		} else {
			l += "\n" + std::string(24, ' ');
		}
		return l + text + "\n";
	};
	if (!positionals_.empty()) {
		h += "\npositional arguments:\n";
		for (const auto& p : positionals_) {
			h += line(p.metavar, p.help);
		}
	}
	std::vector<std::string> group_order{""};
	for (const auto& o : options_) {
		if (std::find(group_order.begin(), group_order.end(), o.group) ==
		    group_order.end()) {
			group_order.push_back(o.group);
		}
	}
	for (const auto& g : group_order) {
		h += "\n" + (g.empty() ? std::string("options") : g) + ":\n";
		for (const auto& [name, text] : groups_) {
			if (name == g) {
				h += "  " + text + "\n\n";
			}
		}
		if (g.empty()) {
			h += line("-h, --help", "show this help message and exit");
		}
		for (const auto& o : options_) {
			if (o.group == g) {
				std::string text = o.help;
				const std::string marker = "%(default)s";
				const auto at = text.find(marker);
				if (at != std::string::npos) {
					text.replace(at, marker.size(), o.default_value.value_or(""));
				}
				h += line(invocation(o), text);
			}
		}
	}
	return h;
}

} // namespace itgm::cli

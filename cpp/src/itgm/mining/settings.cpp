#include "itgm/mining/settings.hpp"

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::mining {

namespace {

void check_int(const char* name, int value, int least) {
	if (value < least) {
		throw MiningError(std::string(name) + " must be an int >= " +
		                  std::to_string(least) + ", got " + std::to_string(value));
	}
}

// The value called name among values, which name_of names.
template <typename T, std::size_t N>
T from_name(const char* what, const std::string& name, const T (&values)[N],
            const char* (*name_of)(T)) {
	std::string names;
	for (T value : values) {
		if (name == name_of(value)) {
			return value;
		}
		names += (names.empty() ? "" : ", ") + detail::py_repr(name_of(value));
	}
	throw MiningError("unknown " + std::string(what) + " " + detail::py_repr(name) +
	                  "; expected one of " + names);
}

} // namespace

const char* automorphisms_name(Automorphisms automorphisms) {
	return automorphisms == Automorphisms::canonical ? "canonical" : "lookup";
}

Automorphisms automorphisms_from_name(const std::string& name) {
	return from_name("automorphisms", name, automorphism_sources, &automorphisms_name);
}

const char* save_instances_name(SaveInstances save_instances) {
	switch (save_instances) {
	case SaveInstances::none:
		return "none";
	case SaveInstances::chosen:
		return "chosen";
	case SaveInstances::all:
		return "all";
	}
	return "";
}

SaveInstances save_instances_from_name(const std::string& name) {
	return from_name("save_instances", name, save_instances_choices,
	                 &save_instances_name);
}

void Settings::check() const {
	check_int("top_k", top_k, 1);
	check_int("min_instances", min_instances, 1);
	if (max_size) {
		check_int("max_size", *max_size, 0);
	}
}

} // namespace itgm::mining

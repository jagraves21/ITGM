#include "itgad/extra_code.hpp"

#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/integers.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/errors.hpp"

namespace itgad {

using namespace itgm::codes;
using itgm::DecodeError;
using itgm::IntSet;
using itgm::Labeling;
using itgm::Part;

namespace {

// The roles of itgm::edge_ends that the code needs.
constexpr int member = 0, tail = 1;

Part part_of(bool directed) {
	return directed ? Part::directed : Part::undirected;
}

// The edge's labels and those of each new vertex, each with its part.
std::vector<std::pair<Part, const IntSet*>> label_sets(const Attachment& a) {
	std::vector<std::pair<Part, const IntSet*>> out = {
	    {part_of(a.directed), &a.labels}};
	for (const auto& x : a.outside) {
		out.emplace_back(Part::vertex, &x.second);
	}
	return out;
}

std::vector<std::uint64_t> wide(const IntSet& set) {
	std::vector<std::uint64_t> out;
	for (int x : set) {
		out.push_back(static_cast<std::uint64_t>(x));
	}
	return out;
}

} // namespace

ExtraCode::ExtraCode(const itgm::Graph& norm, const itgm::GraphType& type,
                     const itgm::Alphabets& alphabets)
    : num_vertices_(static_cast<std::uint64_t>(norm.num_vertices())), type_(type),
      alphabets_(alphabets), roles_(type.loops ? 3 : 2),
      mixed_(type.directedness == itgm::Directedness::mixed) {}

std::uint64_t ExtraCode::length(const Attachment& a) const {
	const std::uint64_t inside = a.inside.size(), outside = a.outside.size();
	std::uint64_t bits = 2 + (mixed_ ? 1U : 0U) + delta_length(inside) +
	                     subset_length(num_vertices_, inside) +
	                     delta_length(outside + 1);
	if (a.directed) {
		bits += (inside + outside) * uniform_length(roles_);
	}
	for (const auto& [part, labels] : label_sets(a)) {
		const auto size = static_cast<std::uint64_t>(alphabets_.size(part));
		if (type_.labeling(part) == Labeling::single) {
			bits += uniform_length(size);
		} else if (type_.labeling(part) == Labeling::multi) {
			bits += delta_length(labels->size()) + subset_length(size, labels->size());
		}
	}
	return bits;
}

double ExtraCode::theoretical_length(const Attachment& a) const {
	const std::uint64_t inside = a.inside.size(), outside = a.outside.size();
	double bits = static_cast<double>(2 + (mixed_ ? 1U : 0U) + delta_length(inside)) +
	              subset_theoretical_length(num_vertices_, inside) +
	              static_cast<double>(delta_length(outside + 1));
	if (a.directed) {
		bits +=
		    static_cast<double>(inside + outside) * uniform_theoretical_length(roles_);
	}
	for (const auto& [part, labels] : label_sets(a)) {
		const auto size = static_cast<std::uint64_t>(alphabets_.size(part));
		if (type_.labeling(part) == Labeling::single) {
			bits += uniform_theoretical_length(size);
		} else if (type_.labeling(part) == Labeling::multi) {
			bits += static_cast<double>(delta_length(labels->size()));
			bits += subset_theoretical_length(size, labels->size());
		}
	}
	return bits;
}

Bits ExtraCode::encode(const Attachment& a) const {
	BitWriter w;
	w.write(3, 2);
	if (mixed_) {
		w.write_bit(a.directed ? 1 : 0);
	}
	delta_encode(w, a.inside.size());
	std::vector<std::uint64_t> xs, roles;
	for (const auto& [x, role] : a.inside) {
		xs.push_back(static_cast<std::uint64_t>(x));
		roles.push_back(static_cast<std::uint64_t>(role));
	}
	for (const auto& x : a.outside) {
		roles.push_back(static_cast<std::uint64_t>(x.first));
	}
	subset_encode(w, xs, num_vertices_);
	delta_encode(w, a.outside.size() + 1);
	if (a.directed) {
		for (std::uint64_t role : roles) {
			uniform_encode(w, role - tail, roles_);
		}
	}
	for (const auto& [part, labels] : label_sets(a)) {
		const auto size = static_cast<std::uint64_t>(alphabets_.size(part));
		if (type_.labeling(part) == Labeling::single) {
			uniform_encode(w, static_cast<std::uint64_t>(labels->front()), size);
		} else if (type_.labeling(part) == Labeling::multi) {
			delta_encode(w, labels->size());
			subset_encode(w, wide(*labels), size);
		}
	}
	return w.bits();
}

Attachment ExtraCode::decode(const Bits& bits) const {
	BitReader r(bits);
	if (r.read(2) != 3) {
		throw DecodeError("this is not the codeword of an extra edge");
	}
	Attachment out;
	out.directed =
	    mixed_ ? r.read_bit() == 1 : type_.directedness == itgm::Directedness::directed;
	const auto subset = [&](std::uint64_t n) {
		const std::uint64_t k = delta_decode(r);
		if (k > n) {
			throw DecodeError("a set of " + std::to_string(k) +
			                  ", but there are only " + std::to_string(n));
		}
		return itgm::detail::to_int_set(subset_decode(r, n, k));
	};
	const auto label_set = [&](Part part) -> IntSet {
		const auto size = static_cast<std::uint64_t>(alphabets_.size(part));
		switch (type_.labeling(part)) {
		case Labeling::none:
			return {};
		case Labeling::single:
			return {static_cast<int>(uniform_decode(r, size))};
		default:
			return subset(size);
		}
	};
	const auto role = [&] {
		return out.directed ? tail + static_cast<int>(uniform_decode(r, roles_))
		                    : member;
	};
	const IntSet xs = subset(num_vertices_);
	const std::uint64_t added = delta_decode(r) - 1;
	for (int x : xs) {
		out.inside.emplace_back(x, role());
	}
	std::vector<int> roles;
	if (out.directed) {
		for (std::uint64_t i = 0; i < added; ++i) {
			roles.push_back(role());
		}
	}
	out.labels = label_set(part_of(out.directed));
	for (std::uint64_t i = 0; i < added; ++i) {
		out.outside.emplace_back(out.directed ? roles[i] : member,
		                         label_set(Part::vertex));
	}
	if (!r.at_end()) {
		throw DecodeError(std::to_string(r.remaining()) + " bits are left over");
	}
	return out;
}

} // namespace itgad

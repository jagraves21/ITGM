#include "itgad/change_code.hpp"

#include <algorithm>
#include <string>
#include <tuple>
#include <utility>

#include "itgm/codes/integers.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/errors.hpp"

#include "itgad/errors.hpp"

namespace itgad {

using namespace itgm::codes;
using itgm::DecodeError;

ChangeCode::ChangeCode(itgm::Graph norm, const itgm::GraphType& type,
                       const itgm::Alphabets& alphabets)
    : norm_(std::move(norm)), type_(type), alphabets_(alphabets) {}

std::vector<bool> ChangeCode::kept(const std::vector<bool>& gone) const {
	std::vector<bool> out;
	for (int x = 0; x < norm_.num_vertices(); ++x) {
		const auto& at = norm_.incident_edges(x);
		out.push_back(std::any_of(at.begin(), at.end(), [&](int k) {
			return !gone[static_cast<std::size_t>(k)];
		}));
	}
	return out;
}

std::vector<ChangeCode::Slot> ChangeCode::slots(const std::vector<bool>& gone) const {
	std::vector<Slot> out;
	const std::vector<bool> stays = kept(gone);
	for (std::size_t x = 0; x < stays.size(); ++x) {
		if (stays[x]) {
			for (int label : norm_.vertex_labels()[x]) {
				out.push_back({ChangeKind::vertex_label, static_cast<int>(x), label,
				               itgm::Part::vertex});
			}
		}
	}
	for (std::size_t k = 0; k < gone.size(); ++k) {
		if (!gone[k]) {
			const itgm::Edge& edge = norm_.edges()[k];
			for (int label : edge.labels()) {
				out.push_back(
				    {ChangeKind::edge_label, static_cast<int>(k), label, edge.part()});
			}
		}
	}
	return out;
}

std::optional<std::uint64_t> ChangeCode::others(itgm::Part part) const {
	if (type_.labeling(part) == itgm::Labeling::multi) {
		return std::nullopt;
	}
	return static_cast<std::uint64_t>(alphabets_.size(part) - 1);
}

ChangeCode::Split ChangeCode::split(const std::vector<Change>& changes) const {
	Split out;
	std::vector<bool> gone(norm_.num_edges());
	for (const Change& c : changes) {
		if (c.kind == ChangeKind::missing_edge) {
			if (c.where < 0 || static_cast<std::size_t>(c.where) >= gone.size()) {
				throw AnomalyError("the norm has no edge " + std::to_string(c.where));
			}
			gone[static_cast<std::size_t>(c.where)] = true;
		}
	}
	for (std::size_t k = 0; k < gone.size(); ++k) {
		if (gone[k]) {
			out.missing.push_back(k);
		}
	}
	const std::vector<Slot> all = slots(gone);
	out.slots = all.size();
	for (const Change& c : changes) {
		if (c.kind != ChangeKind::vertex_label && c.kind != ChangeKind::edge_label) {
			continue;
		}
		const auto at = std::find_if(all.begin(), all.end(), [&](const Slot& s) {
			return s.kind == c.kind && s.where == c.where && c.label == s.label;
		});
		if (at == all.end()) {
			throw AnomalyError("the norm has no such label left");
		}
		const auto n = others(at->part);
		if (n.has_value() != c.found.has_value() || c.found == c.label ||
		    (c.found && *c.found < 0)) {
			throw AnomalyError("the label found does not fit the type");
		}
		const auto slot = static_cast<std::uint64_t>(at - all.begin());
		if (n) {
			const int value = *c.found - (*c.found > *c.label ? 1 : 0);
			out.changed.push_back({slot, static_cast<std::uint64_t>(value), *n});
		} else {
			out.changed.push_back({slot, 0, 1});
		}
	}
	std::sort(out.changed.begin(), out.changed.end(),
	          [](const Changed& a, const Changed& b) { return a.slot < b.slot; });
	return out;
}

std::uint64_t ChangeCode::length(const std::vector<Change>& changes) const {
	const Split s = split(changes);
	std::uint64_t bits = delta_length(s.missing.size() + 1) +
	                     subset_length(norm_.num_edges(), s.missing.size()) +
	                     delta_length(s.changed.size() + 1) +
	                     subset_length(s.slots, s.changed.size());
	for (const Changed& c : s.changed) {
		bits += uniform_length(c.others);
	}
	return bits;
}

double ChangeCode::theoretical_length(const std::vector<Change>& changes) const {
	const Split s = split(changes);
	double labels = 0;
	for (const Changed& c : s.changed) {
		labels += uniform_theoretical_length(c.others);
	}
	return static_cast<double>(delta_length(s.missing.size() + 1)) +
	       subset_theoretical_length(norm_.num_edges(), s.missing.size()) +
	       static_cast<double>(delta_length(s.changed.size() + 1)) +
	       subset_theoretical_length(s.slots, s.changed.size()) + labels;
}

Bits ChangeCode::encode(const std::vector<Change>& changes) const {
	const Split s = split(changes);
	BitWriter w;
	delta_encode(w, s.missing.size() + 1);
	subset_encode(w, s.missing, norm_.num_edges());
	delta_encode(w, s.changed.size() + 1);
	std::vector<std::uint64_t> where;
	for (const Changed& c : s.changed) {
		where.push_back(c.slot);
	}
	subset_encode(w, where, s.slots);
	for (const Changed& c : s.changed) {
		uniform_encode(w, c.value, c.others);
	}
	return w.bits();
}

std::vector<Change> ChangeCode::decode(const Bits& bits) const {
	BitReader r(bits);
	const auto subset = [&](std::uint64_t n) {
		const std::uint64_t k = delta_decode(r) - 1;
		if (k > n) {
			throw DecodeError(std::to_string(k) + " changes, but there are only " +
			                  std::to_string(n) + " places");
		}
		return subset_decode(r, n, k);
	};
	std::vector<Change> out;
	std::vector<bool> gone(norm_.num_edges());
	for (std::uint64_t k : subset(norm_.num_edges())) {
		gone[k] = true;
		out.push_back({ChangeKind::missing_edge, static_cast<int>(k)});
	}
	const std::vector<bool> stays = kept(gone);
	for (std::size_t x = 0; x < stays.size(); ++x) {
		if (!stays[x]) {
			out.push_back({ChangeKind::missing_vertex, static_cast<int>(x)});
		}
	}
	const std::vector<Slot> all = slots(gone);
	for (std::uint64_t i : subset(all.size())) {
		const Slot& s = all[i];
		std::optional<int> found;
		if (const auto n = others(s.part)) {
			if (*n == 0) {
				throw DecodeError("a label changed, but there is no other");
			}
			found = static_cast<int>(uniform_decode(r, *n));
			*found += *found >= s.label ? 1 : 0;
		}
		out.push_back({s.kind, s.where, s.label, found});
	}
	if (!r.at_end()) {
		throw DecodeError(std::to_string(r.remaining()) + " bits are left over");
	}
	const auto key = [](const Change& c) {
		const bool on_edge =
		    c.kind == ChangeKind::edge_label || c.kind == ChangeKind::missing_edge;
		return std::make_tuple(on_edge, c.where, c.label);
	};
	std::sort(out.begin(), out.end(),
	          [&](const Change& a, const Change& b) { return key(a) < key(b); });
	return out;
}

} // namespace itgad

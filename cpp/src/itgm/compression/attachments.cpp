#include "itgm/compression/attachments.hpp"

#include <algorithm>
#include <cmath>

#include "itgm/bigint.hpp"
#include "itgm/codes/integers.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

namespace {

using itgm::detail::contains;

// How many pattern vertices one end may name, and how many such sets there are.
struct EndSets {
	int p, lo, hi;
	BigUint count;

	// size is the number of vertices of an undirected compressed edge.
	EndSets(const Scheme& scheme, Part part, std::size_t size)
	    : p(scheme.pattern.num_vertices()), lo(1) {
		const GraphType& t = scheme.content;
		if (part == Part::directed) {
			hi = t.hyper ? p : 1;
		} else if (t.hyper) {
			hi = p;
		} else {
			hi = size >= 2 ? 1 : 2;
		}
		if (part == Part::undirected && size == 1 && !t.loops) {
			lo = 2;
		}
		hi = std::min(hi, p);
		lo = std::min(lo, hi);
		count = below(hi + 1);
	}

	// The number of allowed sets with fewer than s elements.
	BigUint below(int s) const {
		BigUint total;
		for (int k = lo; k < s; ++k) {
			total += binomial(k);
		}
		return total;
	}

	BigUint binomial(int k) const {
		return codes::binomial(static_cast<std::uint64_t>(p),
		                       static_cast<std::uint64_t>(k));
	}

	std::uint64_t width() const {
		return (count - BigUint(1)).bit_length();
	}

	double bits(bool theoretical) const {
		if (!theoretical) {
			return static_cast<double>(width());
		}
		return count.log2();
	}

	BigUint index(const IntSet& ports) const {
		const int s = static_cast<int>(ports.size());
		if (s < lo || s > hi) {
			throw CompressionError("an end with " + std::to_string(s) +
			                       " pattern vertices is not allowed");
		}
		return below(s) + codes::rank_subset({ports.begin(), ports.end()},
		                                     static_cast<std::uint64_t>(p));
	}

	IntSet at(BigUint index) const {
		for (int s = lo; s <= hi; ++s) {
			const BigUint c = binomial(s);
			if (index < c) {
				const auto set =
				    codes::unrank_subset(index, static_cast<std::uint64_t>(p),
					                     static_cast<std::uint64_t>(s));
				return itgm::detail::to_int_set(set);
			}
			index -= c;
		}
		throw DecodeError("an attachment index is out of range");
	}
};

// The three kinds of ends.
struct AllEnds {
	EndSets directed, loop, plain;

	explicit AllEnds(const Scheme& scheme)
	    : directed(scheme, Part::directed, 0), loop(scheme, Part::undirected, 1),
	      plain(scheme, Part::undirected, 2) {}

	const EndSets& of(const Edge& e) const {
		if (e.is_directed()) {
			return directed;
		}
		return e.vertices().size() == 1 ? loop : plain;
	}
};

// For each pattern vertex and then edge: the labels it lacks, in order (none for an
// element of a part that is not multi-labeled).
std::vector<IntSet> missing_labels(const Scheme& scheme) {
	std::vector<IntSet> out;
	auto add = [&](Part part, const IntSet& labels) {
		IntSet lacks;
		if (scheme.multi_labeled(part)) {
			for (int x = 0; x < scheme.alphabets.size(part); ++x) {
				if (!contains(labels, x)) {
					lacks.push_back(x);
				}
			}
		}
		out.push_back(std::move(lacks));
	};
	for (const IntSet& labels : scheme.pattern.vertex_labels()) {
		add(Part::vertex, labels);
	}
	for (const Edge& e : scheme.pattern.edges()) {
		add(e.part(), e.labels());
	}
	return out;
}

} // namespace

Attachments Attachments::renumbered(const std::vector<int>& vertex_order,
                                    const std::vector<int>& edge_order) const {
	std::vector<int> renamed(vertex_order.size());
	for (std::size_t i = 0; i < vertex_order.size(); ++i) {
		renamed[static_cast<std::size_t>(vertex_order[i])] = static_cast<int>(i);
	}
	Attachments out;
	out.ends.reserve(edge_order.size());
	for (int e : edge_order) {
		std::vector<End> sides = ends[static_cast<std::size_t>(e)];
		for (End& side : sides) {
			for (auto& at : side) {
				at.first = renamed[static_cast<std::size_t>(at.first)];
			}
			std::sort(side.begin(), side.end());
		}
		out.ends.push_back(std::move(sides));
	}
	for (const auto& [v, sets] : extra) {
		out.extra.emplace(renamed[static_cast<std::size_t>(v)], sets);
	}
	return out;
}

std::vector<int> detail::lam_vertices(const Graph& graph, const Scheme& scheme) {
	const IntSet lam{scheme.lam};
	std::vector<int> out;
	for (int v = 0; v < graph.num_vertices(); ++v) {
		if (graph.vertex_labels()[static_cast<std::size_t>(v)] == lam) {
			out.push_back(v);
		}
	}
	return out;
}

detail::AttachmentLengths::AttachmentLengths(const Scheme& scheme, bool theoretical)
    : theoretical_(theoretical) {
	const AllEnds all(scheme);
	bits_[0] = all.directed.bits(theoretical);
	bits_[1] = all.loop.bits(theoretical);
	bits_[2] = all.plain.bits(theoretical);
	for (const IntSet& labels : missing_labels(scheme)) {
		missing_.push_back(labels.size());
		flags_ += labels.empty() ? 0U : 1U;
	}
}

double
detail::AttachmentLengths::ends(const std::vector<Edge>& edges,
                                const std::vector<std::vector<End>>& ends) const {
	double total = 0;
	for (std::size_t j = 0; j < edges.size(); ++j) {
		const Edge& e = edges[j];
		const int kind = e.is_directed() ? 0 : (e.vertices().size() == 1 ? 1 : 2);
		std::size_t count = 0;
		for (const End& side : ends[j]) {
			count += side.size();
		}
		total += static_cast<double>(count) * bits_[kind];
	}
	return total;
}

double detail::AttachmentLengths::extra(const std::map<int, std::vector<IntSet>>& extra,
                                        std::size_t instances) const {
	double total = static_cast<double>(instances * flags_);
	for (const auto& item : extra) {
		for (std::size_t j = 0; j < item.second.size(); ++j) {
			const std::size_t e = item.second[j].size();
			if (!e) {
				continue;
			}
			const std::uint64_t a = missing_[j];
			if (theoretical_) {
				total += std::log2(static_cast<double>(a)) + codes::lg_binomial(a, e);
			} else {
				total += static_cast<double>(codes::ceil_lg(a) +
				                             codes::ceil_lg_binomial(a, e));
			}
		}
	}
	return total;
}

void encode_attachments(codes::BitWriter& writer, const Graph& graph,
                        const Attachments& attachments, const Scheme& scheme) {
	const AllEnds all(scheme);
	for (std::size_t j = 0; j < graph.num_edges(); ++j) {
		const EndSets& sets = all.of(graph.edges()[j]);
		for (const End& side : attachments.ends[j]) {
			for (const auto& at : side) {
				writer.write(sets.index(at.second), sets.width());
			}
		}
	}
	const std::vector<IntSet> missing = missing_labels(scheme);
	for (int v : detail::lam_vertices(graph, scheme)) {
		const auto it = attachments.extra.find(v);
		for (std::size_t j = 0; j < missing.size(); ++j) {
			if (missing[j].empty()) {
				continue;
			}
			const IntSet have =
			    it == attachments.extra.end() ? IntSet{} : it->second.at(j);
			writer.write_bit(have.empty() ? 0 : 1);
			if (have.empty()) {
				continue;
			}
			const std::uint64_t a = missing[j].size();
			writer.write(have.size() - 1, codes::ceil_lg(a));
			std::vector<std::uint64_t> ranks;
			for (int x : have) {
				const auto at =
				    std::lower_bound(missing[j].begin(), missing[j].end(), x);
				if (at == missing[j].end() || *at != x) {
					throw CompressionError("extra label " + std::to_string(x) +
					                       " is not missing from the pattern");
				}
				ranks.push_back(static_cast<std::uint64_t>(at - missing[j].begin()));
			}
			writer.write(codes::rank_subset(ranks, a),
			             codes::ceil_lg_binomial(a, have.size()));
		}
	}
}

Attachments decode_attachments(codes::BitReader& reader, const Graph& graph,
                               const Scheme& scheme) {
	const AllEnds all(scheme);
	const std::vector<int> lams = detail::lam_vertices(graph, scheme);
	Attachments out;
	for (const Edge& e : graph.edges()) {
		const EndSets& sets = all.of(e);
		auto read_side = [&](const IntSet& side) {
			End end;
			for (int v : side) {
				if (contains(lams, v)) {
					end.emplace_back(v, sets.at(reader.read_big(sets.width())));
				}
			}
			return end;
		};
		std::vector<End> sides;
		if (e.is_directed()) {
			sides.push_back(read_side(e.tail()));
			sides.push_back(read_side(e.head()));
		} else {
			sides.push_back(read_side(e.vertices()));
		}
		out.ends.push_back(std::move(sides));
	}
	const std::vector<IntSet> missing = missing_labels(scheme);
	for (int v : lams) {
		std::vector<IntSet> extra;
		bool any = false;
		for (const IntSet& labels : missing) {
			IntSet have;
			if (!labels.empty() && reader.read_bit() == 1) {
				const std::uint64_t a = labels.size();
				const std::uint64_t e = reader.read(codes::ceil_lg(a)) + 1;
				if (e > a) {
					throw DecodeError("too many extra labels");
				}
				const BigUint rank = reader.read_big(codes::ceil_lg_binomial(a, e));
				if (rank >= codes::binomial(a, e)) {
					throw DecodeError("an extra-labels rank is out of range");
				}
				for (std::uint64_t x : codes::unrank_subset(rank, a, e)) {
					have.push_back(labels[static_cast<std::size_t>(x)]);
				}
				any = true;
			}
			extra.push_back(std::move(have));
		}
		if (any) {
			out.extra.emplace(v, std::move(extra));
		}
	}
	return out;
}

} // namespace itgm::compression

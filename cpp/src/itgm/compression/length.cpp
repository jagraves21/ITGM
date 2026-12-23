#include "itgm/compression/length.hpp"

#include <algorithm>
#include <array>
#include <map>

#include "itgm/compression/detail/rewrite.hpp"
#include "itgm/compression/header.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

namespace {

// Counts of set sizes that can go up and down.
using Sizes = std::array<std::map<std::uint64_t, std::int64_t>, 3>;

double length_of(const codes::GraphCode& code, const codes::GraphStats& stats,
                 bool theoretical) {
	return theoretical ? code.theoretical_length_of(stats)
	                   : static_cast<double>(code.length_of(stats));
}

double measure(const Graph& data, const Graph& pattern,
               const std::vector<Instance>& instances, const LengthOptions& options,
               bool theoretical) {
	const Scheme scheme = detail::prepare(data, pattern, instances, options.mode,
	                                      options.graph_type, options.check);
	return detail::Measurer(data, scheme, options.config, theoretical,
	                        instances.size())(instances);
}

Score score(const Graph& data, const Graph& pattern,
            const std::vector<Instance>& instances, const LengthOptions& options,
            bool theoretical) {
	const Scheme scheme = detail::prepare(data, pattern, instances, options.mode,
	                                      options.graph_type, options.check);
	const codes::GraphCode code(scheme.data_type, data.alphabets(), options.config);
	Score out;
	out.pattern = length_of(code, codes::GraphStats::of(pattern), theoretical);
	out.data = detail::Measurer(data, scheme, options.config, theoretical,
	                            instances.size())(instances);
	out.uncompressed = length_of(code, codes::GraphStats::of(data), theoretical);
	return out;
}

} // namespace

detail::Measurer::Measurer(const Graph& data, const Scheme& scheme,
                           const codes::CodeConfig& config, bool theoretical,
                           std::size_t uses)
    : scheme_(scheme), config_(config), theoretical_(theoretical),
      rewriter_(data, scheme, uses), base_(codes::GraphStats::of(data)),
      lengths_(scheme, theoretical),
      header_(is_lossless(scheme.mode)
                  ? static_cast<double>(header_length(
                        scheme.data_type, scheme.mode == Mode::lossless_ports))
				  : 0) {}

codes::GraphStats detail::Measurer::stats(const Instance* instances, std::size_t count,
                                          Rewrite& rw) {
	rw = rewriter_(instances, count);
	const Graph& data = rewriter_.data();
	const auto k = static_cast<std::int64_t>(count);
	const auto removed = k * scheme_.pattern.num_vertices();
	Sizes sizes;
	for (std::size_t part = 0; part < 3; ++part) {
		for (const auto& [size, number] : base_.label_sizes[part]) {
			sizes[part][size] = static_cast<std::int64_t>(number);
		}
	}
	// Parts that the compressed graph views as labeled: every element gets label 0.
	std::array<bool, 3> viewed{};
	for (Part part : {Part::undirected, Part::directed}) {
		const auto i = static_cast<std::size_t>(part);
		viewed[i] = scheme_.ports && scheme_.data_type.labeling(part) == Labeling::none;
		if (viewed[i]) {
			std::int64_t total = 0;
			for (const auto& item : sizes[i]) {
				total += item.second;
			}
			sizes[i] = {{1, total}};
		}
	}
	auto& vertices = sizes[0];
	const std::int64_t added = k + rw.bridges;
	if (scheme_.data_type.vertex_labeling == Labeling::none) {
		vertices = {{1, data.num_vertices() - removed}};
	} else {
		for (std::size_t i = 0; i < count; ++i) {
			for (int v : instances[i].vertices) {
				--vertices[data.vertex_labels()[static_cast<std::size_t>(v)].size()];
			}
		}
	}
	vertices[1] += added;

	auto undirected = static_cast<std::int64_t>(base_.num_undirected);
	auto directed = static_cast<std::int64_t>(base_.num_directed);
	auto plus = static_cast<std::int64_t>(base_.ones_plus);
	auto minus = static_cast<std::int64_t>(base_.ones_minus);
	const auto change = [&](const Edge& e, std::size_t size, std::int64_t sign) {
		(e.is_directed() ? directed : undirected) += sign;
		plus += sign * static_cast<std::int64_t>(e.plus().size());
		minus += sign * static_cast<std::int64_t>(e.minus().size());
		sizes[static_cast<std::size_t>(e.part())][size] += sign;
	};
	for (int e : rw.touched) {
		const Edge& edge = data.edges()[static_cast<std::size_t>(e)];
		change(edge,
		       viewed[static_cast<std::size_t>(edge.part())] ? 1 : edge.labels().size(),
		       -1);
	}
	for (const Edge& edge : rw.edges) {
		change(edge, edge.labels().size(), 1);
	}

	// Unchecked instances that overlap can take out more than there is.
	bool overlap = data.num_vertices() - removed + added < 1 || undirected < 0 ||
	               directed < 0 || plus < 0 || minus < 0;
	for (const auto& part : sizes) {
		for (const auto& item : part) {
			overlap = overlap || item.second < 0;
		}
	}
	if (overlap) {
		throw CompressionError("the instances overlap");
	}

	codes::GraphStats out;
	out.num_vertices =
	    static_cast<std::uint64_t>(data.num_vertices() - removed + added);
	out.num_undirected = static_cast<std::uint64_t>(undirected);
	out.num_directed = static_cast<std::uint64_t>(directed);
	out.ones_plus = static_cast<std::uint64_t>(plus);
	out.ones_minus = static_cast<std::uint64_t>(minus);
	for (std::size_t part = 0; part < 3; ++part) {
		for (const auto& [size, number] : sizes[part]) {
			if (number) {
				out.label_sizes[part].emplace_back(size,
				                                   static_cast<std::uint64_t>(number));
			}
		}
	}
	return out;
}

double detail::Measurer::attachments(const Rewrite& rw, std::size_t instances) const {
	if (scheme_.mode != Mode::lossless) {
		return 0;
	}
	return lengths_.ends(rw.edges, rw.ends) + lengths_.extra(rw.extra, instances);
}

double detail::Measurer::operator()(const std::vector<Instance>& instances) {
	Rewrite rw;
	const codes::GraphStats counts = stats(instances.data(), instances.size(), rw);
	const codes::GraphCode code(result_type(scheme_, rw), scheme_.compressed_alphabets,
	                            config_);
	return length_of(code, counts, theoretical_) + header_ +
	       attachments(rw, instances.size());
}

std::pair<codes::GraphStats, GraphType>
compressed_stats(const Graph& data, const Graph& pattern,
                 const std::vector<Instance>& instances,
                 const CompressOptions& options) {
	const Scheme scheme = detail::prepare(data, pattern, instances, options.mode,
	                                      options.graph_type, options.check);
	detail::Rewrite rw;
	auto stats = detail::Measurer(data, scheme, {}, false, instances.size())
	                 .stats(instances.data(), instances.size(), rw);
	return {std::move(stats), detail::result_type(scheme, rw)};
}

std::uint64_t compressed_length(const Graph& data, const Graph& pattern,
                                const std::vector<Instance>& instances,
                                const LengthOptions& options) {
	return static_cast<std::uint64_t>(
	    measure(data, pattern, instances, options, false));
}

double theoretical_compressed_length(const Graph& data, const Graph& pattern,
                                     const std::vector<Instance>& instances,
                                     const LengthOptions& options) {
	return measure(data, pattern, instances, options, true);
}

Score mdl_score(const Graph& data, const Graph& pattern,
                const std::vector<Instance>& instances, const LengthOptions& options) {
	return score(data, pattern, instances, options, false);
}

Score theoretical_mdl_score(const Graph& data, const Graph& pattern,
                            const std::vector<Instance>& instances,
                            const LengthOptions& options) {
	return score(data, pattern, instances, options, true);
}

} // namespace itgm::compression

#include "itgm/compression/collection.hpp"

#include <algorithm>
#include <array>
#include <map>
#include <numeric>
#include <set>
#include <string>
#include <tuple>
#include <utility>

#include "itgm/codes/graph_code.hpp"
#include "itgm/codes/integers.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/compression/codeword.hpp"
#include "itgm/compression/detail/collection.hpp"
#include "itgm/compression/detail/exact.hpp"
#include "itgm/errors.hpp"

namespace itgm::compression {

namespace {

// -- the type of a collection -------------------------------------------------------

constexpr std::uint64_t directedness_values = 3; // sent in the order of the enum

GraphType without_absent_labels(GraphType t) {
	if (t.directedness == Directedness::undirected) {
		t.directed_labeling = Labeling::none;
	} else if (t.directedness == Directedness::directed) {
		t.undirected_labeling = Labeling::none;
	}
	return t;
}

constexpr std::array<bool GraphType::*, 3> flags = {
    &GraphType::loops, &GraphType::hyper, &GraphType::multi};

// Calls flag(member) or labels(part) for each feature of the declared type that the
// header sends one bit about, in order.
template <typename Flag, typename Labels>
void each_question(const GraphType& declared, Flag flag, Labels labels) {
	for (auto name : flags) {
		if (declared.*name) {
			flag(name);
		}
	}
	for (Part part : parts) {
		if (declared.labeling(part) == Labeling::multi) {
			labels(part);
		}
	}
}

void encode_header(codes::BitWriter& writer, const GraphType& declared,
                   const GraphType& used) {
	if (declared.directedness == Directedness::mixed) {
		codes::uniform_encode(writer, static_cast<std::uint64_t>(used.directedness),
		                      directedness_values);
	}
	each_question(
	    declared, [&](auto name) { writer.write_bit(used.*name ? 1 : 0); },
	    [&](Part part) {
		    writer.write_bit(used.labeling(part) == Labeling::multi ? 1 : 0);
	    });
}

GraphType decode_header(codes::BitReader& reader, const GraphType& declared) {
	GraphType t = declared;
	if (declared.directedness == Directedness::mixed) {
		t.directedness = static_cast<Directedness>(
		    codes::uniform_decode(reader, directedness_values));
	}
	each_question(
	    declared, [&](auto name) { t.*name = reader.read(1) != 0; },
	    [&](Part part) {
		    t.set_labeling(part, reader.read(1) ? Labeling::multi : Labeling::single);
	    });
	return without_absent_labels(t);
}

// -- the list of compressed graphs --------------------------------------------------

void check_list(std::uint64_t n, std::uint64_t m) {
	if (m > n) {
		throw CompressionError("cannot compress " + std::to_string(m) + " of " +
		                       std::to_string(n) + " graphs");
	}
}

double list_bits(std::uint64_t n, std::uint64_t m, bool theoretical) {
	return theoretical ? theoretical_list_length(n, m)
	                   : static_cast<double>(list_length(n, m));
}

// -- arguments ----------------------------------------------------------------------

// The checked arguments that every function here shares.
class Collection {
public:
	Collection(const Dataset& data, const Graph& pattern, const LengthOptions& options,
	           bool theoretical)
	    : data_(data), pattern_(pattern), options_(options), theoretical_(theoretical),
	      declared_(checked_type(data, pattern, options)), type_(declared_),
	      code_(declared_, data.alphabets(), options.config) {
		if (is_lossless(options.mode) && !single()) {
			type_ = used_type(data, declared_);
			header_ = detail::collection_header_length(declared_, theoretical);
			code_ = codes::GraphCode(type_, data.alphabets(), options.config);
		}
		options_.graph_type = type_;
		options_.check = false;
		// A pattern with a feature that no graph has occurs nowhere.
		fits_ = pattern.can_view_as(type_);
	}

	bool single() const {
		return data_.size() == 1;
	}
	bool fits() const {
		return fits_;
	}
	double header() const {
		return header_;
	}
	const GraphType& declared() const {
		return declared_;
	}
	const GraphType& type() const {
		return type_;
	}
	const codes::GraphCode& code() const {
		return code_;
	}

	// The length of graph i with the ordinary code.
	double plain(std::size_t i) const {
		return length(code_, data_[i]);
	}
	std::vector<double> plain() const {
		std::vector<double> out;
		for (std::size_t i = 0; i < data_.size(); ++i) {
			out.push_back(plain(i));
		}
		return out;
	}
	double compressed(std::size_t i, const std::vector<Instance>& instances) const {
		return theoretical_ ? theoretical_compressed_length(data_[i], pattern_,
		                                                    instances, options_)
		                    : static_cast<double>(compressed_length(
		                          data_[i], pattern_, instances, options_));
	}
	double length(const codes::GraphCode& code, const Graph& g) const {
		return theoretical_ ? code.theoretical_length(g)
		                    : static_cast<double>(code.length(g));
	}
	// The bits before the graphs when m of them are compressed.
	double start(std::size_t m) const {
		return header_ + list_bits(data_.size(), m, theoretical_);
	}

	// Calls call(), whose errors about graph i then name it.
	template <typename Call>
	auto in_graph(std::size_t i, Call call) const {
		try {
			return call();
		} catch (const CompressionError& exc) {
			if (single()) {
				throw;
			}
			throw CompressionError("graph " + std::to_string(i) + ": " + exc.what());
		}
	}

	void check_lists(const InstanceLists& instances) const {
		if (instances.size() != data_.size()) {
			throw CompressionError(std::to_string(instances.size()) +
			                       " lists of instances for " +
			                       std::to_string(data_.size()) + " graphs");
		}
	}

	// Checks the instances and returns the graphs to compress.
	std::vector<int> given(const InstanceLists& instances,
	                       const std::optional<std::vector<int>>& compressed,
	                       bool check) const {
		check_lists(instances);
		std::vector<int> chosen;
		if (single()) {
			chosen = {0};
		} else if (!compressed) {
			for (std::size_t i = 0; i < instances.size(); ++i) {
				if (!instances[i].empty()) {
					chosen.push_back(static_cast<int>(i));
				}
			}
		} else {
			const std::set<int> sorted(compressed->begin(), compressed->end());
			chosen.assign(sorted.begin(), sorted.end());
			const auto n = static_cast<int>(data_.size());
			if (!chosen.empty() && (chosen.front() < 0 || chosen.back() >= n)) {
				const int bad = chosen.front() < 0 ? chosen.front() : chosen.back();
				throw CompressionError("there is no graph " + std::to_string(bad) +
				                       "; the collection has " + std::to_string(n));
			}
			for (std::size_t i = 0; i < instances.size(); ++i) {
				if (!instances[i].empty() && !sorted.count(static_cast<int>(i))) {
					throw CompressionError(
					    "graph " + std::to_string(i) +
					    " has instances, but is not to be compressed");
				}
			}
		}
		if (!chosen.empty() && !fits_) {
			throw CompressionError("the pattern does not occur in any graph");
		}
		if (check) {
			for (std::size_t i = 0; i < instances.size(); ++i) {
				in_graph(i, [&] {
					check_instances(data_[i], pattern_, instances[i], type_);
				});
			}
		}
		return chosen;
	}

	// The length of everything when the graphs in chosen are compressed.
	double length(const InstanceLists& instances,
	              const std::vector<int>& chosen) const {
		double out = start(chosen.size());
		auto next = chosen.begin();
		for (std::size_t i = 0; i < data_.size(); ++i) {
			if (next != chosen.end() && *next == static_cast<int>(i)) {
				++next;
				out += in_graph(i, [&] { return compressed(i, instances[i]); });
			} else {
				out += plain(i);
			}
		}
		return out;
	}

private:
	static GraphType checked_type(const Dataset& data, const Graph& pattern,
	                              const LengthOptions& options) {
		check_labels(data);
		const GraphType t = options.graph_type.value_or(data.minimal_type());
		data.validate(t);
		check_pattern(pattern, data[0], t);
		return t;
	}

	const Dataset& data_;
	const Graph& pattern_;
	LengthOptions options_;
	bool theoretical_;
	GraphType declared_;
	// What the graphs are coded with.
	GraphType type_;
	codes::GraphCode code_;
	double header_ = 0;
	bool fits_ = false;
};

double measure(const Dataset& data, const Graph& pattern,
               const InstanceLists& instances,
               const std::optional<std::vector<int>>& compressed,
               const LengthOptions& options, bool theoretical) {
	const Collection c(data, pattern, options, theoretical);
	return c.length(instances, c.given(instances, compressed, options.check));
}

Score score(const Dataset& data, const Graph& pattern, const InstanceLists& instances,
            const std::optional<std::vector<int>>& compressed,
            const LengthOptions& options, bool theoretical) {
	const Collection c(data, pattern, options, theoretical);
	const codes::GraphCode code(c.declared(), data.alphabets(), options.config);
	const std::vector<double> plain = c.plain();
	Score out;
	out.pattern = c.length(code, pattern);
	out.data = c.length(instances, c.given(instances, compressed, options.check));
	out.uncompressed = std::accumulate(plain.begin(), plain.end(), c.header());
	return out;
}

} // namespace

namespace detail {

double collection_header_length(const GraphType& declared, bool theoretical) {
	double length = 0;
	if (declared.directedness == Directedness::mixed) {
		length += theoretical
		              ? codes::uniform_theoretical_length(directedness_values)
					  : static_cast<double>(codes::uniform_length(directedness_values));
	}
	each_question(declared, [&](auto) { ++length; }, [&](Part) { ++length; });
	return length;
}

std::vector<double> list_lengths(std::uint64_t n, bool theoretical) {
	std::vector<double> out;
	out.reserve(n + 1);
	for (std::uint64_t m = 0; m <= n; ++m) {
		out.push_back(list_bits(n, m, theoretical));
	}
	return out;
}

std::vector<int> choose_graphs(double plain, const std::vector<double>& lists,
                               const std::vector<Listable>& candidates) {
	std::size_t forced = 0;
	using Rank = std::tuple<bool, double, double, int>;
	std::vector<Rank> order; // not forced, -saved, -instances, graph
	order.reserve(candidates.size());
	for (const Listable& x : candidates) {
		forced += x.forced ? 1 : 0;
		order.emplace_back(!x.forced, -round6(x.saved),
		                   -static_cast<double>(x.instances), x.graph);
	}
	std::sort(order.begin(), order.end());
	double length = plain;
	std::int64_t instances = 0;
	std::optional<SetScore> best;
	std::size_t size = 0;
	for (std::size_t m = 0; m <= order.size(); ++m) {
		if (m) {
			length += std::get<1>(order[m - 1]);
			instances -= static_cast<std::int64_t>(std::get<2>(order[m - 1]));
		}
		if (m < forced) {
			continue;
		}
		const auto found = score(Objective::length, instances, length + lists[m]);
		if (!best || found < *best) {
			best = found;
			size = m;
		}
	}
	std::vector<int> out;
	for (std::size_t m = 0; m < size; ++m) {
		out.push_back(std::get<3>(order[m]));
	}
	std::sort(out.begin(), out.end());
	return out;
}

} // namespace detail

void check_labels(const Dataset& data) {
	for (Part part : parts) {
		std::optional<std::size_t> labeled;
		std::optional<std::size_t> unlabeled;
		for (std::size_t i = 0; i < data.size(); ++i) {
			const Graph& g = data[i];
			if (part != Part::vertex &&
			    std::none_of(g.edges().begin(), g.edges().end(),
			                 [&](const Edge& e) { return e.part() == part; })) {
				continue;
			}
			auto& first =
			    g.minimal_type().labeling(part) == Labeling::none ? unlabeled : labeled;
			if (!first) {
				first = i;
			}
		}
		if (labeled && unlabeled) {
			const std::string what = part == Part::vertex
			                             ? "vertices"
			                             : std::string(part_name(part)) + " edges";
			throw GraphError("the " + what + " of graph " + std::to_string(*labeled) +
			                 " are labeled, but those of graph " +
			                 std::to_string(*unlabeled) +
			                 " are not, so no graph type fits both");
		}
	}
}

GraphType used_type(const Dataset& data, const GraphType& data_type) {
	const GraphType m = data.minimal_type();
	GraphType t = data_type;
	for (auto name : flags) {
		t.*name = data_type.*name && m.*name;
	}
	if (data_type.directedness == Directedness::mixed) {
		t.directedness = m.directedness;
	}
	for (Part part : parts) {
		if (data_type.labeling(part) == Labeling::multi) {
			t.set_labeling(part, m.labeling(part) == Labeling::multi
			                         ? Labeling::multi
									 : Labeling::single);
		}
	}
	return without_absent_labels(t);
}

std::uint64_t list_length(std::uint64_t n, std::uint64_t m) {
	check_list(n, m);
	return n == 1 ? 0 : codes::uniform_length(n + 1) + codes::subset_length(n, m);
}

double theoretical_list_length(std::uint64_t n, std::uint64_t m) {
	check_list(n, m);
	return n == 1 ? 0
	              : codes::uniform_theoretical_length(n + 1) +
	                    codes::subset_theoretical_length(n, m);
}

InstanceLists find_in_collection(const Dataset& data, const Graph& pattern,
                                 std::optional<std::uint64_t> limit) {
	check_labels(data);
	if (data.size() == 1) {
		return {find_instances(data[0], pattern, limit)};
	}
	check_pattern(pattern, data[0], data.minimal_type());
	InstanceLists out;
	std::optional<std::uint64_t> left = limit;
	for (const Graph& g : data) {
		out.emplace_back();
		// A graph without a feature of the pattern has no instance of it.
		if (!pattern.can_view_as(g.minimal_type())) {
			continue;
		}
		try {
			out.back() = find_instances(g, pattern, left);
		} catch (const CompressionError& exc) {
			if (std::string(exc.what()).find("more than") == std::string::npos) {
				throw;
			}
			throw CompressionError("the pattern has more than " +
			                       std::to_string(*limit) + " instances");
		}
		if (left) {
			*left -= out.back().size();
		}
	}
	return out;
}

CollectionSelection select_in_collection(const Dataset& data, const Graph& pattern,
                                         const InstanceLists& instances,
                                         const SelectOptions& options) {
	const Collection c(data, pattern, options, options.theoretical);
	c.check_lists(instances);
	const std::vector<double> plain = c.plain();
	CollectionSelection out;
	out.method = options.method == Method::greedy  ? Method::greedy
	             : options.method == Method::swaps ? Method::swaps
	                                               : Method::exact;
	if (!c.fits()) {
		if (std::any_of(instances.begin(), instances.end(),
		                [](const auto& x) { return !x.empty(); })) {
			throw CompressionError("the pattern does not occur in any graph");
		}
		out.instances = instances;
		out.length = std::accumulate(plain.begin(), plain.end(), c.start(0));
		out.optimal = out.method == Method::exact;
		return out;
	}
	SelectOptions each = options;
	each.graph_type = c.type();
	std::vector<double> lengths;
	for (std::size_t i = 0; i < data.size(); ++i) {
		if (instances[i].empty() && !c.single()) {
			out.instances.emplace_back();
			lengths.push_back(c.compressed(i, {}));
			continue;
		}
		Selection s = c.in_graph(
		    i, [&] { return select_instances(data[i], pattern, instances[i], each); });
		if (c.single()) {
			return {{std::move(s.instances)}, {0}, s.length, s.method, s.optimal};
		}
		if (s.method == Method::swaps) {
			out.method = Method::swaps;
		}
		out.instances.push_back(std::move(s.instances));
		lengths.push_back(s.length);
	}
	std::vector<detail::Listable> candidates;
	for (std::size_t i = 0; i < data.size(); ++i) {
		const std::size_t count = out.instances[i].size();
		candidates.push_back({static_cast<int>(i), plain[i] - lengths[i], count,
		                      count != 0 && options.objective == Objective::size});
	}
	out.compressed = detail::choose_graphs(
	    std::accumulate(plain.begin(), plain.end(), 0.0),
	    detail::list_lengths(data.size(), options.theoretical), candidates);
	out.length = c.start(out.compressed.size());
	auto next = out.compressed.begin();
	for (std::size_t i = 0; i < data.size(); ++i) {
		if (next != out.compressed.end() && *next == static_cast<int>(i)) {
			++next;
			out.length += lengths[i];
		} else {
			out.instances[i].clear();
			out.length += plain[i];
		}
	}
	out.optimal = out.method == Method::exact;
	return out;
}

std::uint64_t collection_length(const Dataset& data, const Graph& pattern,
                                const InstanceLists& instances,
                                const std::optional<std::vector<int>>& compressed,
                                const LengthOptions& options) {
	return static_cast<std::uint64_t>(
	    measure(data, pattern, instances, compressed, options, false));
}

double theoretical_collection_length(const Dataset& data, const Graph& pattern,
                                     const InstanceLists& instances,
                                     const std::optional<std::vector<int>>& compressed,
                                     const LengthOptions& options) {
	return measure(data, pattern, instances, compressed, options, true);
}

Score collection_score(const Dataset& data, const Graph& pattern,
                       const InstanceLists& instances,
                       const std::optional<std::vector<int>>& compressed,
                       const LengthOptions& options) {
	return score(data, pattern, instances, compressed, options, false);
}

Score theoretical_collection_score(const Dataset& data, const Graph& pattern,
                                   const InstanceLists& instances,
                                   const std::optional<std::vector<int>>& compressed,
                                   const LengthOptions& options) {
	return score(data, pattern, instances, compressed, options, true);
}

codes::Bits encode_collection(const Dataset& data, const Graph& pattern,
                              const InstanceLists& instances,
                              const std::optional<std::vector<int>>& compressed,
                              const LengthOptions& options) {
	const Collection c(data, pattern, options, false);
	const std::vector<int> chosen = c.given(instances, compressed, options.check);
	codes::BitWriter writer;
	if (!c.single()) {
		if (is_lossless(options.mode)) {
			encode_header(writer, c.declared(), c.type());
		}
		codes::uniform_encode(writer, chosen.size(), data.size() + 1);
		codes::subset_encode(writer, {chosen.begin(), chosen.end()}, data.size());
	}
	CompressOptions each;
	each.mode = options.mode;
	each.graph_type = c.type();
	each.check = false;
	auto next = chosen.begin();
	for (std::size_t i = 0; i < data.size(); ++i) {
		if (next != chosen.end() && *next == static_cast<int>(i)) {
			++next;
			const Compressed made = c.in_graph(
			    i, [&] { return compress(data[i], pattern, instances[i], each); });
			writer.write_bits(encode_compressed(made, options.config));
		} else {
			c.code().encode_to(writer, data[i]);
		}
	}
	return writer.bits();
}

std::vector<Graph> decode_collection(const codes::Bits& bits, std::uint64_t count,
                                     const Graph& pattern, const GraphType& data_type,
                                     const Alphabets& alphabets,
                                     const codes::CodeConfig& config, Mode mode) {
	if (!is_lossless(mode)) {
		throw CompressionError(std::string(mode_name(mode)) + " compression is lossy");
	}
	if (count < 1) {
		throw CompressionError("count must be an int >= 1, got " +
		                       std::to_string(count));
	}
	codes::BitReader reader(bits);
	GraphType t = data_type;
	std::vector<std::uint64_t> listed = {0};
	if (count > 1) {
		t = decode_header(reader, data_type);
		const std::uint64_t m = codes::uniform_decode(reader, count + 1);
		listed = codes::subset_decode(reader, count, m);
	}
	if (!listed.empty() && !pattern.can_view_as(t)) {
		throw DecodeError("a graph is compressed by a pattern that does not fit it");
	}
	const codes::GraphCode code(t, alphabets, config);
	std::vector<Graph> graphs;
	auto next = listed.begin();
	for (std::uint64_t i = 0; i < count; ++i) {
		if (next != listed.end() && *next == i) {
			++next;
			graphs.push_back(
			    decode_compressed(reader, pattern, t, alphabets, config, mode));
		} else {
			graphs.push_back(code.decode_from(reader));
		}
	}
	if (!reader.at_end()) {
		throw DecodeError(std::to_string(reader.remaining()) +
		                  " bits left after the codeword");
	}
	return graphs;
}

} // namespace itgm::compression

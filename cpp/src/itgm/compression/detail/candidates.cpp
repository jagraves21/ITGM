#include "itgm/compression/detail/candidates.hpp"

#include <algorithm>
#include <limits>
#include <tuple>

#include "itgm/codes/matrix.hpp"
#include "itgm/codes/subsets.hpp"
#include "itgm/compression/detail/rewrite.hpp"
#include "itgm/detail/sets.hpp"
#include "itgm/interrupt.hpp"

namespace itgm::compression::detail {

namespace {

constexpr double infinity = std::numeric_limits<double>::infinity();

// The counts that can differ between instances, by name.
std::map<CountName, std::int64_t> flat(const codes::GraphStats& stats) {
	std::map<CountName, std::int64_t> out;
	out[{plus_ones, 0}] = static_cast<std::int64_t>(stats.ones_plus);
	out[{minus_ones, 0}] = static_cast<std::int64_t>(stats.ones_minus);
	for (int part = 0; part < 3; ++part) {
		for (const auto& [size, count] :
		     stats.label_sizes[static_cast<std::size_t>(part)]) {
			out[{part, size}] = static_cast<std::int64_t>(count);
		}
	}
	return out;
}

std::int64_t get(const std::map<CountName, std::int64_t>& counts,
                 const CountName& name) {
	const auto it = counts.find(name);
	return it == counts.end() ? 0 : it->second;
}

} // namespace

std::size_t KeyHash::operator()(const Key& key) const {
	std::size_t seed = static_cast<std::size_t>(key.k);
	itgm::detail::hash_items(seed, key.change);
	return seed;
}

// Lower bounds for Candidates::least_graph_length.
//
// Each further instance moves every count by at least its smallest and at most its
// largest change, so after `more` of them each count lies in a known interval. The
// code's components are bounded one by one:
//
// * the vertex count, edge counts and single labels are known exactly;
// * a matrix's count of ones is sent in a length that does not decrease with it, and
//   lg C(N, x) rises and then falls in x, so its smallest value on an interval is at
//   one of the two ends;
// * the label sets of a multi-labeled part cost at least their subset codes, less the
//   most that `more` instances can remove, with the set sizes sent in as many bits as
//   the elements that no instance can remove need.
class Bounds {
public:
	explicit Bounds(const Candidates& c);
	double least(const Key& key, std::int64_t more);

private:
	struct Labels {
		int part;
		std::vector<std::tuple<CountName, int, double>> ranks; // name, index, bits
		double bits;        // sent for each set's size
		double bits_length; // the length of that number itself
		double most;        // what one more instance can take off the subset codes
	};

	double rank(std::uint64_t n, std::uint64_t k) const {
		return c_.theoretical_ ? codes::lg_binomial(n, k)
		                       : static_cast<double>(codes::ceil_lg_binomial(n, k));
	}
	// The position of a count in the change vectors, or -1.
	int index(const CountName& name) const {
		const auto it = std::lower_bound(c_.names_.begin(), c_.names_.end(), name);
		return it != c_.names_.end() && *it == name
		           ? static_cast<int>(it - c_.names_.begin())
				   : -1;
	}
	Labels labels(int part) const;
	double matrix(int which, std::int64_t m, std::int64_t n, const Key& key,
	              std::int64_t more);

	const Candidates& c_;
	Change low_, high_;
	std::unordered_map<Key, double, KeyHash> matrices_; // by m and (n, lo, hi)
	std::unordered_map<std::int64_t, double> fixed_;
	std::vector<Labels> labels_;
};

Bounds::Bounds(const Candidates& c) : c_(c) {
	low_ = high_ = c.changes_.at(0);
	for (const Change& change : c.changes_) {
		for (std::size_t j = 0; j < change.size(); ++j) {
			low_[j] = std::min(low_[j], change[j]);
			high_[j] = std::max(high_[j], change[j]);
		}
	}
	for (const codes::Component& comp : c.code_.components()) {
		if (comp.kind == codes::Component::Kind::multi_labels) {
			labels_.push_back(labels(static_cast<int>(comp.part)));
		}
	}
}

Bounds::Labels Bounds::labels(int part) const {
	const auto alphabet =
	    static_cast<std::uint64_t>(c_.code_.alphabets().size(static_cast<Part>(part)));
	std::map<CountName, std::int64_t> names; // the values are not used
	names.insert(c_.base_counts_.begin(), c_.base_counts_.end());
	names.insert(c_.same_.begin(), c_.same_.end());
	for (const CountName& name : c_.names_) {
		names.emplace(name, 0);
	}
	Labels out{part, {}, 0, 0, -infinity};
	// Elements that some instance removes may all go; the others stay.
	std::uint64_t largest = 1;
	for (const auto& item : names) {
		const CountName& name = item.first;
		if (name.first != part) {
			continue;
		}
		const int j = index(name);
		std::int64_t per = std::max<std::int64_t>(0, -get(c_.same_, name));
		if (j >= 0) {
			per = std::max(per, -low_[static_cast<std::size_t>(j)]);
		}
		const std::int64_t removable = per * static_cast<std::int64_t>(c_.size());
		if (get(c_.base_counts_, name) > removable) {
			largest = std::max(largest, name.second);
		}
		out.ranks.emplace_back(name, j, rank(alphabet, name.second));
	}
	out.bits = static_cast<double>(codes::ceil_lg(largest));
	out.bits_length = static_cast<double>(codes::integer_length(
	    c_.code_.config().integer_code, codes::ceil_lg(largest) + 1));
	for (const Change& change : c_.changes_) {
		double added = 0;
		for (const auto& [name, j, bits] : out.ranks) {
			if (j >= 0) {
				added +=
				    bits * static_cast<double>(change[static_cast<std::size_t>(j)]);
			}
		}
		out.most = std::max(out.most, -added);
	}
	return out;
}

double Bounds::matrix(int which, std::int64_t m, std::int64_t n, const Key& key,
                      std::int64_t more) {
	if (n == 0) {
		return 0;
	}
	const CountName name{which, 0};
	std::int64_t lo = get(c_.base_counts_, name);
	std::int64_t hi = lo;
	const int at = index(name);
	if (at < 0) {
		lo = hi = lo + (key.k + more) * get(c_.same_, name);
	} else {
		const auto j = static_cast<std::size_t>(at);
		lo += key.change[j] + more * low_[j];
		hi += key.change[j] + more * high_[j];
	}
	lo = std::max(lo, n); // every column has a one
	hi = std::min(hi, m * n);
	if (lo > hi) {
		return infinity;
	}
	const auto [it, inserted] = matrices_.try_emplace(Key{m, {n, lo, hi}}, 0.0);
	if (inserted) {
		const auto u = [](std::int64_t x) { return static_cast<std::uint64_t>(x); };
		const codes::CodeConfig& config = c_.code_.config();
		it->second = static_cast<double>(codes::integer_length(
		                 config.integer_code,
		                 codes::count_value(config.count_code, u(lo), u(m), u(n)))) +
		             std::min(rank(u(m * n), u(lo)), rank(u(m * n), u(hi)));
	}
	return it->second;
}

double Bounds::least(const Key& key, std::int64_t more) {
	using Kind = codes::Component::Kind;
	const std::int64_t k = key.k + more;
	const std::int64_t counts[3] = {
	    static_cast<std::int64_t>(c_.base_.num_vertices) + k * c_.per_instance_[0],
	    static_cast<std::int64_t>(c_.base_.num_undirected) + k * c_.per_instance_[1],
	    static_cast<std::int64_t>(c_.base_.num_directed) + k * c_.per_instance_[2]};
	const auto [n, nu, nd] = counts;
	if (n < 1 || nu < 0 || nd < 0) {
		return infinity;
	}
	const auto& components = c_.code_.components();
	const auto [fixed, inserted] = fixed_.try_emplace(k, c_.header_);
	if (inserted) {
		codes::GraphStats stats;
		stats.num_vertices = static_cast<std::uint64_t>(n);
		stats.num_undirected = static_cast<std::uint64_t>(nu);
		stats.num_directed = static_cast<std::uint64_t>(nd);
		for (const codes::Component& comp : components) {
			if (comp.kind != Kind::plus_matrix && comp.kind != Kind::minus_matrix &&
			    comp.kind != Kind::multi_labels) {
				fixed->second +=
				    c_.theoretical_
				        ? c_.code_.component_theoretical_length(comp, stats)
						: static_cast<double>(c_.code_.component_length(comp, stats));
			}
		}
	}
	double total = fixed->second;
	for (const codes::Component& comp : components) {
		if (comp.kind == Kind::plus_matrix) {
			total += matrix(plus_ones, n, nu + nd, key, more);
		} else if (comp.kind == Kind::minus_matrix) {
			total += matrix(minus_ones, n, nd, key, more);
		}
	}
	for (const Labels& part : labels_) {
		double ranked = 0;
		for (const auto& [name, j, bits] : part.ranks) {
			const std::int64_t count =
			    get(c_.base_counts_, name) +
			    (j < 0 ? k * get(c_.same_, name)
				       : key.change[static_cast<std::size_t>(j)]);
			ranked += static_cast<double>(count) * bits;
		}
		total += part.bits_length + static_cast<double>(counts[part.part]) * part.bits +
		         std::max(0.0, ranked - static_cast<double>(more) * part.most);
	}
	return total;
}

Candidates::Candidates(const Graph& data, const std::vector<Instance>& instances,
                       const Scheme& scheme, const codes::CodeConfig& config,
                       bool theoretical)
    : instances_(instances), scheme_(scheme), theoretical_(theoretical),
      code_(scheme.compressed_type, scheme.compressed_alphabets, config),
      at_(static_cast<std::size_t>(data.num_vertices())),
      per_instance_{
          1 - scheme.pattern.num_vertices(),
          -static_cast<std::int64_t>(scheme.pattern.undirected_edges().size()),
          -static_cast<std::int64_t>(scheme.pattern.directed_edges().size())} {
	Measurer measure(data, scheme, config, theoretical, instances.size());
	header_ = measure.header();
	Rewrite rw;
	base_ = measure.stats(nullptr, 0, rw);
	base_counts_ = flat(base_);

	// How each instance changes each count, by name; most change few.
	std::vector<std::map<CountName, std::int64_t>> changes;
	std::map<CountName, std::pair<std::int64_t, std::size_t>> first; // value, how often
	for (std::size_t i = 0; i < instances.size(); ++i) {
		itgm::detail::poll_interrupt();
		const auto after = flat(measure.stats(&instances[i], 1, rw));
		std::map<CountName, std::int64_t> change;
		const auto note = [&](const CountName& name, std::int64_t d) {
			if (d != 0) {
				change.emplace(name, d);
				auto& at = first.try_emplace(name, d, 0).first->second;
				at.second += at.first == d ? 1 : 0;
			}
		};
		for (const auto& [name, count] : base_counts_) {
			note(name, get(after, name) - count);
		}
		for (const auto& [name, count] : after) {
			if (!base_counts_.count(name)) {
				note(name, count);
			}
		}
		changes.push_back(std::move(change));
		costs_.push_back(measure.attachments(rw, 1));
		for (int v : instances[i].vertices) {
			at_[static_cast<std::size_t>(v)].push_back(static_cast<int>(i));
		}
	}
	for (const auto& [name, at] : first) {
		if (at.second == instances.size()) {
			same_[name] = at.first;
		} else {
			names_.push_back(name);
		}
	}
	for (const auto& change : changes) {
		Change row;
		for (const CountName& name : names_) {
			row.push_back(get(change, name));
		}
		changes_.push_back(std::move(row));
	}
}

Candidates::~Candidates() = default;

std::size_t Candidates::overlaps(int i) const {
	std::size_t total = 0;
	for (int v : vertices(i)) {
		total += at(v).size();
	}
	return total;
}

Total Candidates::zero() const {
	return {{0, Change(names_.size(), 0)}, 0};
}

void Candidates::add(Total& total, int i) const {
	++total.key.k;
	total.cost += cost(i);
	const Change& d = change(i);
	for (std::size_t j = 0; j < d.size(); ++j) {
		total.key.change[j] += d[j];
	}
}

void Candidates::remove(Total& total, int i) const {
	--total.key.k;
	total.cost -= cost(i);
	const Change& d = change(i);
	for (std::size_t j = 0; j < d.size(); ++j) {
		total.key.change[j] -= d[j];
	}
}

Total Candidates::total(const std::vector<int>& chosen) const {
	Total out = zero();
	for (int i : chosen) {
		add(out, i);
	}
	return out;
}

codes::GraphStats Candidates::stats(const Key& key) const {
	std::map<CountName, std::int64_t> counts = base_counts_;
	for (const auto& [name, d] : same_) {
		counts[name] += key.k * d;
	}
	for (std::size_t j = 0; j < names_.size(); ++j) {
		counts[names_[j]] += key.change[j];
	}
	const auto after = [&](std::uint64_t base, int which) {
		return static_cast<std::uint64_t>(static_cast<std::int64_t>(base) +
		                                  key.k * per_instance_[which]);
	};
	codes::GraphStats out;
	out.num_vertices = after(base_.num_vertices, 0);
	out.num_undirected = after(base_.num_undirected, 1);
	out.num_directed = after(base_.num_directed, 2);
	for (const auto& [name, count] : counts) {
		const auto value = static_cast<std::uint64_t>(count);
		if (name.first == plus_ones) {
			out.ones_plus = value;
		} else if (name.first == minus_ones) {
			out.ones_minus = value;
		} else if (count) {
			out.label_sizes[static_cast<std::size_t>(name.first)].emplace_back(
			    name.second, value);
		}
	}
	return out;
}

double Candidates::graph_length(const Key& key) {
	const auto it = lengths_.find(key);
	if (it != lengths_.end()) {
		return it->second;
	}
	const codes::GraphStats counts = stats(key);
	const double length =
	    header_ + (theoretical_ ? code_.theoretical_length_of(counts)
		                        : static_cast<double>(code_.length_of(counts)));
	lengths_.emplace(key, length);
	return length;
}

double Candidates::least_graph_length(const Key& key, std::int64_t more) {
	if (!bounds_) {
		bounds_ = std::make_unique<Bounds>(*this);
	}
	return bounds_->least(key, more);
}

} // namespace itgm::compression::detail

// itgm/compression/detail/matcher.hpp -- matching pattern edges to data edges (not
// public API).
#pragma once

#include <functional>
#include <unordered_map>
#include <vector>

#include "itgm/compression/instances.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::compression::detail {

// The data's edges by their ends, to match pattern edges against. The data and the
// pattern must outlive it. Not for several threads at once.
class Matcher {
public:
	Matcher(const Graph& data, const Graph& pattern);

	const Graph& data() const {
		return data_;
	}
	const Graph& pattern() const {
		return pattern_;
	}
	// Whether two ways to lay the pattern over the same vertices and edges can
	// differ: only by which extra labels they leave.
	bool every_way() const {
		return every_way_;
	}
	// Whether some data edge can play pattern edge k when pattern vertex x is laid
	// over data vertex f[x].
	bool matches(int k, const std::vector<int>& f) const;
	// The data edges that can.
	std::vector<int> edges(int k, const std::vector<int>& f) const;
	// Calls visit with every way to choose distinct data edges for all the pattern's
	// edges, until it returns false. Unless every_way, each set of data edges comes
	// once: pattern edges with the same ends and labels then take data edges in
	// increasing order.
	void assignments(const std::vector<int>& f,
	                 const std::function<bool(const std::vector<int>&)>& visit) const;
	// complete_instance for this data and pattern.
	Instance complete(const std::vector<int>& vertices) const;

private:
	// The ends of an edge.
	struct Key {
		bool directed;
		IntSet minus, plus;
		friend bool operator==(const Key& a, const Key& b) {
			return a.directed == b.directed && a.minus == b.minus && a.plus == b.plus;
		}
	};
	struct Hash {
		std::size_t operator()(const Key& key) const;
	};
	using Index = std::unordered_map<Key, std::vector<int>, Hash>;
	// The data edges by their ends, built when first used.
	const Index& index() const;
	// The data edges at the image of pattern edge k, or nullptr.
	const std::vector<int>* at_image(int k, const std::vector<int>& f) const;
	bool fits(int edge, int k) const;

	const Graph& data_;
	const Graph& pattern_;
	bool every_way_ = false;
	// For each pattern edge, the last one before it with the same ends and labels, or
	// -1.
	std::vector<int> twin_;
	mutable Index index_;
};

} // namespace itgm::compression::detail

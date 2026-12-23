// itgm/compression/detail/rewrite.hpp -- the work that compress and
// compressed_length share (not public API).
//
// Only edges at instance vertices change, so rewriting costs time in proportion to
// the instances' sizes and degrees. While rewriting, a data vertex v outside the
// instances keeps its number v, instance i becomes vertex n + i and bridge j
// (lossless-ports mode) becomes n + k + j; compress renumbers at the end.
#pragma once

#include <map>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

#include "itgm/codes/graph_code.hpp"
#include "itgm/compression/attachments.hpp"
#include "itgm/compression/instances.hpp"
#include "itgm/compression/scheme.hpp"

namespace itgm::compression::detail {

// The edges at the instances, rewritten.
struct Rewrite {
	std::vector<int> touched; // the data edges at instance vertices, sorted
	std::vector<Edge> edges;
	std::vector<std::vector<End>> ends;       // lossless: one entry per edge
	std::map<int, std::vector<IntSet>> extra; // lossless: by instance
	bool parallel = false; // collapsing: whether distinct parallel edges remain
	int bridges = 0;       // lossless-ports: how many bridge vertices
};

// A value for each data vertex or edge, most of them missing: an array for many
// uses, or a hash table for few, whose cost does not depend on the data's size.
template <typename Value>
class Table {
public:
	Table(std::size_t size, Value missing, bool dense)
	    : missing_(missing), array_(dense ? size : 0, missing), dense_(dense) {}

	Value operator[](int i) const {
		if (dense_) {
			return array_[static_cast<std::size_t>(i)];
		}
		const auto it = map_.find(i);
		return it == map_.end() ? missing_ : it->second;
	}
	void set(int i, Value value) {
		if (dense_) {
			array_[static_cast<std::size_t>(i)] = value;
		} else {
			map_[i] = value;
		}
	}
	void clear(int i) {
		if (dense_) {
			array_[static_cast<std::size_t>(i)] = missing_;
		} else {
			map_.erase(i);
		}
	}

private:
	Value missing_;
	std::vector<Value> array_;
	std::unordered_map<int, Value> map_;
	bool dense_;
};

// Rewrites the edges at sets of instances of one data graph. A call's cost does not
// depend on the size of the data. The data and the scheme must outlive it.
class Rewriter {
public:
	// uses is how many instances the calls will have in all. If they are few, making
	// the rewriter does not depend on the size of the data either.
	Rewriter(const Graph& data, const Scheme& scheme, std::size_t uses);

	Rewrite operator()(const std::vector<Instance>& instances);
	Rewrite operator()(const Instance* instances, std::size_t count);

	const Graph& data() const {
		return data_;
	}
	const Scheme& scheme() const {
		return scheme_;
	}

private:
	int instance_of(int v) const {
		return inst_[v];
	}
	int port_of(int v) const {
		return port_[v];
	}
	IntSet image(const IntSet& vertices) const;
	End end(const IntSet& vertices) const;
	void plain(Rewrite& out, const Instance* instances, std::size_t count) const;
	void with_ports(Rewrite& out, const Instance* instances, std::size_t count) const;

	const Graph& data_;
	const Scheme& scheme_;
	// The instance and pattern vertex of each data vertex, or -1.
	Table<int> inst_;
	Table<int> port_;
	// The instance and pattern edge of each data edge, or -1.
	Table<std::pair<int, int>> edge_;
	Table<char> seen_;
};

// The type of a compressed graph with these rewritten edges.
GraphType result_type(const Scheme& scheme, const Rewrite& rw);

// The scheme for compressing data, after checking the data type, the pattern and
// the instances (only their shapes, without check).
Scheme prepare(const Graph& data, const Graph& pattern,
               const std::vector<Instance>& instances, Mode mode,
               const std::optional<GraphType>& graph_type, bool check);

// L(D | H) for sets of instances of one data graph, from counts alone. The data and
// the scheme must outlive it. uses is as for Rewriter.
class Measurer {
public:
	Measurer(const Graph& data, const Scheme& scheme, const codes::CodeConfig& config,
	         bool theoretical, std::size_t uses);

	// The compressed graph's counts; rw receives its rewritten edges.
	codes::GraphStats stats(const Instance* instances, std::size_t count, Rewrite& rw);
	// The bits of the attachments (0 unless the mode is lossless).
	double attachments(const Rewrite& rw, std::size_t instances) const;
	// The bits of the header (0 in the lossy modes).
	double header() const {
		return header_;
	}
	// L(D | H): a whole number unless theoretical.
	double operator()(const std::vector<Instance>& instances);

private:
	const Scheme& scheme_;
	codes::CodeConfig config_;
	bool theoretical_;
	Rewriter rewriter_;
	codes::GraphStats base_;
	AttachmentLengths lengths_;
	double header_;
};

// Rebuilds the data graph from a graph compressed with port labels.
Graph decompress_ports(const Graph& graph, const Scheme& scheme);

} // namespace itgm::compression::detail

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

// Rewrites the edges at sets of instances of one data graph. It keeps tables the
// size of the data between calls, so a call's cost does not depend on that size.
// The data and the scheme must outlive it.
class Rewriter {
public:
	Rewriter(const Graph& data, const Scheme& scheme);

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
		return inst_[static_cast<std::size_t>(v)];
	}
	int port_of(int v) const {
		return port_[static_cast<std::size_t>(v)];
	}
	IntSet image(const IntSet& vertices) const;
	End end(const IntSet& vertices) const;
	void plain(Rewrite& out, const Instance* instances, std::size_t count) const;
	void with_ports(Rewrite& out, const Instance* instances, std::size_t count) const;

	const Graph& data_;
	const Scheme& scheme_;
	// The instance and pattern vertex of each data vertex, or -1.
	std::vector<int> inst_;
	std::vector<int> port_;
	// The instance and pattern edge of each data edge, or -1.
	std::vector<std::pair<int, int>> edge_;
	std::vector<char> seen_;
};

// The type of a compressed graph with these rewritten edges.
GraphType result_type(const Scheme& scheme, const Rewrite& rw);

// The scheme for compressing data, after checking the data type, the pattern and
// (with check) the instances.
Scheme prepare(const Graph& data, const Graph& pattern,
               const std::vector<Instance>& instances, Mode mode,
               const std::optional<GraphType>& graph_type, bool check);

// L(D | H) for sets of instances of one data graph, from counts alone. The data and
// the scheme must outlive it.
class Measurer {
public:
	Measurer(const Graph& data, const Scheme& scheme, const codes::CodeConfig& config,
	         bool theoretical);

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

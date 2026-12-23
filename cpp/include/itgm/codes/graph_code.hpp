// itgm/codes/graph_code.hpp -- incidence-matrix codes for every graph type,
// assembled from components.
//
// A GraphCode is fixed by a GraphType, the three alphabet sizes and a CodeConfig,
// which the sender and receiver agree on in advance. Its codeword is
//
//     |V| [|E|+1] [|A|+1] Gamma(I+) [Gamma(I-)] [labels...]
//
// where the integers are written in the configured integer code and the
// bracketed parts depend on the type's directedness and labelings. The hyper,
// multi and loops flags only restrict which graphs are valid.
#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/codes/bits.hpp"
#include "itgm/codes/config.hpp"
#include "itgm/graphs/graph.hpp"

namespace itgm::codes {

// The counts that a graph's codeword length depends on.
struct GraphStats {
	std::uint64_t num_vertices = 0;
	std::uint64_t num_undirected = 0;
	std::uint64_t num_directed = 0;
	std::uint64_t ones_plus = 0;
	std::uint64_t ones_minus = 0;
	// label_sizes[part] lists (set size, how many elements) pairs, sorted.
	std::array<std::vector<std::pair<std::uint64_t, std::uint64_t>>, 3> label_sizes;

	static GraphStats of(const Graph& g);
	// The number of elements in part.
	std::uint64_t count(Part part) const;

	friend bool operator==(const GraphStats& a, const GraphStats& b);
};

// One part of a graph codeword.
struct Component {
	enum class Kind {
		vertex_count,
		undirected_count,
		directed_count,
		plus_matrix,
		minus_matrix,
		single_labels,
		multi_labels,
	};
	Kind kind;
	Part part = Part::vertex; // for the label components

	// "vertex count", "I+", "vertex labels", ... as in Python.
	std::string name() const;
};

class GraphCode {
public:
	GraphCode(GraphType graph_type, Alphabets alphabets, CodeConfig config = {});

	const GraphType& graph_type() const {
		return type_;
	}
	const Alphabets& alphabets() const {
		return alphabets_;
	}
	const CodeConfig& config() const {
		return config_;
	}
	// The components of this code, in codeword order.
	const std::vector<Component>& components() const {
		return components_;
	}

	// Throws if g cannot be encoded: it breaks the type or the alphabets.
	void check(const Graph& g) const;

	// The codeword of g split into named pieces, in order.
	std::vector<std::pair<std::string, Bits>> parts(const Graph& g) const;
	// Appends the codeword of g to writer.
	void encode_to(BitWriter& writer, const Graph& g) const;
	Bits encode(const Graph& g) const;

	// Reads one codeword from reader and returns its graph.
	Graph decode_from(BitReader& reader) const;
	// Decodes a whole codeword; leftover bits throw DecodeError.
	Graph decode(const Bits& bits) const;
	Graph decode(const std::string& bits) const;

	// The codeword length of a graph with these counts (no canonical form).
	std::uint64_t length_of(const GraphStats& stats) const;
	double theoretical_length_of(const GraphStats& stats) const;
	// One component's share of these lengths.
	std::uint64_t component_length(const Component& c, const GraphStats& stats) const;
	double component_theoretical_length(const Component& c,
	                                    const GraphStats& stats) const;
	// The codeword length of g.
	std::uint64_t length(const Graph& g) const;
	double theoretical_length(const Graph& g) const;

private:
	void encode_component(const Component& c, BitWriter& w, const Graph& g) const;

	GraphType type_;
	Alphabets alphabets_;
	CodeConfig config_;
	std::vector<Component> components_;
};

// The codeword of g as graph_type (default: its minimal type).
Bits encode(const Graph& g, const std::optional<GraphType>& graph_type = std::nullopt,
            const CodeConfig& config = {});
// Decodes a codeword of graph_type with the given alphabets.
Graph decode(const Bits& bits, const GraphType& graph_type, const Alphabets& alphabets,
             const CodeConfig& config = {});
// The codeword length of g as graph_type (default: its minimal type).
std::uint64_t length(const Graph& g,
                     const std::optional<GraphType>& graph_type = std::nullopt,
                     const CodeConfig& config = {});
double theoretical_length(const Graph& g,
                          const std::optional<GraphType>& graph_type = std::nullopt,
                          const CodeConfig& config = {});
// Bits added by encoding a graph of type t1 with the code of t2. Throws
// CodeError unless t1 <= t2.
int view_offset(const GraphType& t1, const GraphType& t2);

} // namespace itgm::codes

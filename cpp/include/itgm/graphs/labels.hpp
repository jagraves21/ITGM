// itgm/graphs/labels.hpp -- label alphabets and label maps.
//
// Labels are integers 0 .. n-1. There is one alphabet for each part of a graph:
// vertices, undirected edges and directed edges. A graph only needs each
// alphabet's size (Alphabets); the names behind the integers live in optional
// LabelMap objects, used for input, output and display.
#pragma once

#include <array>
#include <cstddef>
#include <optional>
#include <string>
#include <unordered_map>
#include <vector>

namespace itgm {

// A part of a graph that carries its own label alphabet.
enum class Part { vertex = 0, undirected = 1, directed = 2 };

// The three parts, in order.
inline constexpr std::array<Part, 3> parts = {Part::vertex, Part::undirected,
                                              Part::directed};

// The index of a part in an array with an entry for each.
constexpr std::size_t index_of(Part part) {
	return static_cast<std::size_t>(part);
}

// "vertex", "undirected" or "directed".
const char* part_name(Part part);

// The sizes of the vertex, undirected-edge and directed-edge alphabets.
class Alphabets {
public:
	Alphabets() = default;
	Alphabets(int vertex, int undirected, int directed);

	int vertex() const {
		return sizes_[0];
	}
	int undirected() const {
		return sizes_[1];
	}
	int directed() const {
		return sizes_[2];
	}
	int size(Part part) const {
		return sizes_[index_of(part)];
	}
	// A copy with k new labels n, n+1, ..., n+k-1 appended to part's alphabet.
	Alphabets extend(Part part, int k) const;

	// Python's repr: Alphabets(vertex=1, undirected=0, directed=0).
	std::string repr() const;

	friend bool operator==(const Alphabets& a, const Alphabets& b) {
		return a.sizes_ == b.sizes_;
	}
	friend bool operator!=(const Alphabets& a, const Alphabets& b) {
		return !(a == b);
	}

private:
	std::array<int, 3> sizes_ = {0, 0, 0};
};

// An immutable two-way map between label integers 0 .. n-1 and names.
class LabelMap {
public:
	LabelMap() = default;
	// names[i] is the name of label i; names must be distinct.
	explicit LabelMap(std::vector<std::string> names);

	const std::string& name(int label) const;
	int index(const std::string& name) const;
	bool contains(const std::string& name) const {
		return index_.count(name) != 0;
	}
	LabelMap extend(const std::vector<std::string>& names) const;
	const std::vector<std::string>& names() const {
		return names_;
	}
	std::size_t size() const {
		return names_.size();
	}

	friend bool operator==(const LabelMap& a, const LabelMap& b) {
		return a.names_ == b.names_;
	}
	friend bool operator!=(const LabelMap& a, const LabelMap& b) {
		return !(a == b);
	}

private:
	std::vector<std::string> names_;
	std::unordered_map<std::string, int> index_;
};

// Optional label maps for the vertex, undirected-edge and directed-edge parts.
class LabelMaps {
public:
	LabelMaps() = default;
	LabelMaps(std::optional<LabelMap> vertex, std::optional<LabelMap> undirected,
	          std::optional<LabelMap> directed);

	// The map for part, or nullptr if there is none.
	const LabelMap* get(Part part) const;
	void set(Part part, std::optional<LabelMap> map);
	// Whether any part has a map.
	bool any() const;

	friend bool operator==(const LabelMaps& a, const LabelMaps& b) {
		return a.maps_ == b.maps_;
	}
	friend bool operator!=(const LabelMaps& a, const LabelMaps& b) {
		return !(a == b);
	}

private:
	std::array<std::optional<LabelMap>, 3> maps_;
};

} // namespace itgm

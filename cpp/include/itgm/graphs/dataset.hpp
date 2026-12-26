// itgm/graphs/dataset.hpp -- one graph, or a collection of graphs, sharing label
// alphabets.
#pragma once

#include <cstddef>
#include <vector>

#include "itgm/graphs/graph.hpp"
#include "itgm/graphs/labels.hpp"

namespace itgm {

// An immutable dataset of one graph or a list of graphs. Every graph must have
// the same Alphabets. The dataset holds one optional label map per part; each
// must be at least as long as its alphabet.
class Dataset {
public:
	// A single-graph dataset. A Graph can be given wherever a Dataset is wanted.
	Dataset(Graph graph, LabelMaps label_maps = {});
	// A collection; throws GraphError if it is empty or the alphabets differ.
	explicit Dataset(std::vector<Graph> graphs, LabelMaps label_maps = {});

	const std::vector<Graph>& graphs() const {
		return graphs_;
	}
	// True when the dataset was built from one Graph.
	bool is_single() const {
		return is_single_;
	}
	const Alphabets& alphabets() const {
		return graphs_.front().alphabets();
	}
	const LabelMaps& label_maps() const {
		return label_maps_;
	}
	std::size_t size() const {
		return graphs_.size();
	}
	const Graph& operator[](std::size_t i) const {
		return graphs_[i];
	}
	auto begin() const {
		return graphs_.begin();
	}
	auto end() const {
		return graphs_.end();
	}

	// The smallest type that every graph can be viewed as. Graphs with no edges
	// fit any directedness, so they do not affect it.
	GraphType minimal_type() const;
	// Throws GraphTypeError if any graph breaks t.
	void validate(const GraphType& t) const;

	friend bool operator==(const Dataset& a, const Dataset& b) {
		return a.is_single_ == b.is_single_ && a.graphs_ == b.graphs_ &&
		       a.label_maps_ == b.label_maps_;
	}
	friend bool operator!=(const Dataset& a, const Dataset& b) {
		return !(a == b);
	}

private:
	void check();

	std::vector<Graph> graphs_;
	bool is_single_;
	LabelMaps label_maps_;
};

// The graphs of data with their labels renumbered to those of another dataset,
// whose alphabets and label maps are given and which they get the alphabets of. In
// a part where both have label names, labels are matched by name; otherwise they
// keep their numbers. Two files that number the same names differently, as SUBDUE
// and gSpan files do, can then be used together. Throws GraphError if a label has
// no match.
std::vector<Graph> match_labels(const Dataset& data, const Alphabets& alphabets,
                                const LabelMaps& label_maps);

} // namespace itgm

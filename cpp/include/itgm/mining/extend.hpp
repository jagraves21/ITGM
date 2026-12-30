// itgm/mining/extend.hpp -- extending a pattern by one step, and collecting the
// instances of the result.
//
// An instance of a pattern is a set of data edges, with one label chosen for each label
// of the pattern where the data has several, whose graph is isomorphic to the pattern.
// A step adds one edge, with one label on it and on each vertex it brings in, or one
// more label to a vertex or an edge in multi-labeled data. The size of a pattern is its
// number of edges plus its labels beyond the first of each vertex and edge, so a step
// adds 1.
//
// From a complete instance list, Extender::extensions finds every place where some
// instance can take one more step, groups the places into orbits, and gives one
// Extension for each orbit. Its instance list, which is complete too, is collected only
// when asked for.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

#include "itgm/graphs/graph.hpp"
#include "itgm/mining/places.hpp"
#include "itgm/mining/store.hpp"

namespace itgm::mining {

// What identifies an instance; see Extender::key.
using Key = std::vector<int>;

struct KeyHash {
	std::size_t operator()(const Key& key) const;
};

// A step in the data. For a new edge, kind is the place's kind, element the data edge,
// and ends the sorted (role, label number, data vertex) of its new vertices. For a new
// label, kind is vertex_label or edge_label, element the data vertex or edge, and label
// the label.
struct Step {
	struct End {
		int role;
		int label;
		int vertex;
	};
	int kind = 0;
	int element = 0;
	int label = 0;
	std::vector<End> ends;
};

class Parent;
class Extension;

// A pattern and its instances.
struct Found {
	std::shared_ptr<const Graph> graph;
	InstanceListPtr instances;
};

// Finds the extensions of patterns in one data graph.
//
// In a multi-labeled part of the data, a pattern may use only some of an element's
// labels, but at least one. The same edges can then hold instances of several patterns,
// or several instances of one, that differ in the labels they use.
class Extender {
public:
	// from_vertices says that patterns without edges get edges too. Without it, they
	// only get labels, because the search has the single edges anyway.
	explicit Extender(std::shared_ptr<const Graph> data, bool from_vertices = false);

	const Graph& data() const {
		return *data_;
	}

	// The patterns with one vertex, at most one label and no edge.
	std::vector<Found> single_vertices() const;
	// The patterns with one edge and at most one label on each element.
	std::vector<Found> single_edges() const;
	// How many instances those have together.
	std::uint64_t count_vertices() const;
	std::uint64_t count_edges() const;

	// What identifies an instance: its edges, or its vertex if it has none, and which
	// labels it uses of the elements that have several, as sorted numbers. Two
	// instances of any patterns are the same exactly when their keys are equal.
	Key key(const Graph& pattern, const int* vertices, const int* edges) const;

	// Every way to take one step back from an instance: the key of what is left, and
	// the step. What is left may not be connected; no instance has its key then.
	std::vector<std::pair<Key, Step>> undo(const Graph& pattern, const int* vertices,
	                                       const int* edges) const;

	// In how many ways one step can be added to one of the instances. A pattern's
	// extensions have at most this many instances together.
	std::uint64_t count(const Graph& pattern, const InstanceList& instances) const;

	// Calls visit with every pattern made by adding one step to an instance of parent,
	// once for each orbit of places, in a fixed order. Unless from_vertices, a
	// pattern without edges only gets labels. An extension is gone when visit returns.
	void extensions(const Parent& parent,
	                const std::function<void(const Extension&)>& visit) const;

private:
	friend class KeyMaker;
	friend class Parent;
	friend class Extension;

	using Labels = std::vector<int>;
	using Kind = std::pair<bool, Labels>; // whether it is directed, and its labels

	// The numbers of each label of the vertices and edges that have several, sorted by
	// label.
	using Tokens = std::vector<std::pair<int, int>>;

	static int token(const Tokens& tokens, int label);
	Edge edge(int kind, const std::vector<std::pair<int, int>>& ends) const;
	int kind_number(const Edge& e) const;
	int label_number(const Labels& labels) const;

	// Calls visit(place, new vertices) for each choice of labels of data edge e next to
	// an instance that has pattern vertex at[v] at data vertex v, or -1.
	template <typename Visit>
	void new_edges(int e, const std::vector<int>& at, Visit&& visit) const;
	// The edges next to an instance that are not in it, sorted. marks has a zero for
	// each edge, and still does afterwards.
	void around(const InstanceList& instances, std::size_t i, std::vector<char>& marks,
	            std::vector<int>& out) const;

	// The part of undo for the only edge of a pattern, which can leave each of its
	// vertices.
	void undo_only_edge(const Graph& pattern, const int* vertices, int e,
	                    const Key& whole, std::vector<std::pair<Key, Step>>& out) const;

	std::shared_ptr<const Graph> data_;
	bool from_vertices_;
	bool multi_ = false;
	std::vector<Ends> ends_;
	std::vector<Kind> kinds_;    // sorted; a kind's number is its place here
	std::vector<Labels> labels_; // the same for the label sets of single vertices
	std::vector<std::vector<int>> edge_kinds_;    // the kinds each data edge can have
	std::vector<std::vector<int>> vertex_labels_; // and the label sets of each vertex
	int first_vertex_ = 0; // keys number the edges first, then the vertices
	std::vector<Tokens> vertex_tokens_;
	std::vector<Tokens> edge_tokens_;
};

// Makes the keys of one pattern's instances.
class KeyMaker {
public:
	KeyMaker(const Extender& extender, const Graph& pattern);
	// Writes a key to out.
	void operator()(const int* vertices, const int* edges, Key& out) const;

private:
	const Extender& x_;
	std::size_t num_edges_;
	std::vector<std::pair<int, int>> vertex_labels_; // (element, label)
	std::vector<std::pair<int, int>> edge_labels_;
};

// A pattern being extended, and what its extensions share. The instances must be all of
// the pattern's, sorted by key, and generators must generate its automorphisms.
class Parent {
public:
	Parent(const Extender& extender, std::shared_ptr<const Graph> graph,
	       InstanceListPtr instances, std::vector<Permutation> generators);

	const Extender& extender() const {
		return extender_;
	}
	const Graph& graph() const {
		return *graph_;
	}
	const InstanceList& instances() const {
		return *instances_;
	}
	const std::vector<Permutation>& generators() const {
		return generators_;
	}

	// The number of the instance with this key, if there is one.
	std::optional<std::size_t> lookup(const Key& key) const;
	// Calls visit(key, number) for each instance.
	void for_each_key(const std::function<void(const Key&, std::size_t)>& visit) const;
	// The place of step, which must fit instance i, read through its embedding.
	Place place_of(const Step& step, std::size_t i) const;

private:
	friend class Extender;
	friend class Extension;

	Place edge_label_place(std::size_t k, int label) const;
	// The first pattern edge that an edge_label place can stand for.
	std::size_t first_edge(const Place& place) const;
	// Where automorphism a sends each pattern edge. Parallel edges with the same labels
	// are taken in order.
	std::vector<std::size_t> moved_edges(const Permutation& a) const;

	const Extender& extender_;
	std::shared_ptr<const Graph> graph_;
	InstanceListPtr instances_;
	std::vector<Permutation> generators_;
	KeyMaker key_;
	std::vector<std::pair<Ends, std::vector<int>>> edges_; // ends, and kind and labels
};

// The pattern made by adding one step at a place, or at an equivalent one.
class Extension {
public:
	// For each place, records of the number of an instance and then the new edge and
	// its new vertices, or the pattern edge that gets a label.
	using Records = std::vector<std::pair<Place, std::vector<int>>>;

	Extension(const Parent& parent, Orbit reached, Records found);

	const Parent& parent() const {
		return parent_;
	}
	const Place& place() const {
		return reached_.places().front();
	}
	// The orbit of the place.
	const Orbit& reached() const {
		return reached_;
	}
	// The pattern: the parent's vertices and edges, then the new ones.
	const std::shared_ptr<const Graph>& graph() const;
	// How many steps give an instance, which is what collect goes through. There are at
	// least as many as instances.
	std::size_t num_found() const;
	// The data vertices of the instances, one instance after another, without
	// collecting them. Some of the instances can be there more than once.
	std::vector<int> vertices() const;
	// The key of one instance, without collecting them.
	Key one_key() const;
	// All the instances of the pattern.
	InstanceListPtr collect() const;
	// Generators of the pattern's automorphisms, found by looking up what is left of
	// one of its instances after each step back.
	std::vector<Permutation> lookup_generators(const InstanceList& instances) const;

private:
	std::size_t record_width() const;
	// Writes the vertices and edges of the instances, some of them more than once, to
	// out; only the first one if so asked.
	void rows(std::vector<int>& out, bool only_one) const;

	const Parent& parent_;
	Orbit reached_;
	Records found_;
	mutable std::shared_ptr<const Graph> graph_;
};

} // namespace itgm::mining

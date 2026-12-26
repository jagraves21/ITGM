// itgm/mining/places.hpp -- places to extend a pattern at, and the automorphisms that
// make them equivalent.
//
// A place on a pattern describes one new edge: its kind (directedness and labels), the
// pattern vertices at its ends, and the new vertices it brings in. In multi-labeled
// data it can also describe one more label for a vertex or an edge. Two places are
// equivalent when an automorphism of the pattern turns one into the other, and the
// places equivalent to one are its orbit. Extending an instance list keeps it complete
// only if a whole orbit is extended together: the instances are stored with one
// embedding each, so the same extension can show up at different, equivalent places.
//
// A pattern can have a factorial number of automorphisms, so they are never listed. A
// few of them that generate the rest are enough to walk through an orbit. They come
// from the canonical-form search (canonical_generators) or from the instance lists,
// without any search (lookup_generators). Both give the same group.
//
// Everything here follows itgm.mining.places in Python step by step, orders included,
// so that both miners list the vertices of an instance in the same order.
#pragma once

#include <cstddef>
#include <unordered_map>
#include <utility>
#include <vector>

#include "itgm/graphs/graph.hpp"

namespace itgm::mining {

// a[x] is where vertex x goes.
using Permutation = std::vector<int>;

// What a vertex is to an edge.
enum Role : int { member = 0, tail = 1, head = 2, both = 3 };

// An edge's (vertex, role) pairs, sorted.
using Ends = std::vector<std::pair<int, int>>;

// The kinds of the places that add a label.
inline constexpr int edge_label = -1;
inline constexpr int vertex_label = -2;

// Where a pattern can take one more step.
//
// For a new edge: kind is a number from 0 that stands for its directedness and labels,
// inside its ends in the pattern, and outside the sorted role and label number of each
// new vertex, one pair after another. For a new label on a vertex: kind is
// vertex_label, inside the vertex, and outside the label. For one on an edge: kind is
// edge_label, inside the edge's ends, and outside says whether it is directed, each of
// its labels plus one, a 0, and the new label; parallel edges with the same labels
// share the place. An automorphism moves only inside.
struct Place {
	int kind = 0;
	Ends inside;
	std::vector<int> outside;

	friend bool operator==(const Place& a, const Place& b) {
		return a.kind == b.kind && a.inside == b.inside && a.outside == b.outside;
	}
	friend bool operator!=(const Place& a, const Place& b) {
		return !(a == b);
	}
	friend bool operator<(const Place& a, const Place& b);

	// How many vertices a new edge brings in; 0 for a label.
	std::size_t num_new() const {
		return kind >= 0 ? outside.size() / 2 : 0;
	}
};

struct PlaceHash {
	std::size_t operator()(const Place& place) const;
};

// The vertices of edge with their roles.
Ends edge_ends(const Edge& edge);
// ends with each vertex x replaced by a[x].
Ends move_ends(const Ends& ends, const Permutation& a);
// The place that automorphism a turns place into.
Place move_place(const Place& place, const Permutation& a);

// First b, then a.
Permutation compose(const Permutation& a, const Permutation& b);
Permutation inverse(const Permutation& a);
// At most n (n - 1) / 2 permutations of 0 .. n-1 that generate the same group as
// generators (Sims' filter).
std::vector<Permutation> reduced(const std::vector<Permutation>& generators, int n);

// Everything that the group turns a place into, each with one member of the group that
// does it. The place itself comes first, with the identity.
class Orbit {
public:
	Orbit(const Place& place, const std::vector<Permutation>& generators, int n);

	const std::vector<Place>& places() const {
		return places_;
	}
	// The member of the group that turns the first place into places()[i].
	const Permutation& by(std::size_t i) const {
		return by_[i];
	}
	// The same for a place, or nullptr if it is not in the orbit.
	const Permutation* find(const Place& place) const;
	bool contains(const Place& place) const {
		return index_.count(place) != 0;
	}
	std::size_t size() const {
		return places_.size();
	}

private:
	std::vector<Place> places_;
	std::vector<Permutation> by_;
	std::unordered_map<Place, std::size_t, PlaceHash> index_;
};

// Generators of the members of the group that fix a place, given its orbit (Schreier's
// lemma).
std::vector<Permutation> stabilizer(const Orbit& reached,
                                    const std::vector<Permutation>& generators, int n);

// Generators of pattern's automorphisms, from the canonical-form search.
std::vector<Permutation> canonical_generators(const Graph& pattern);
// Generators of the automorphisms of a pattern with one edge, or none: vertices with
// the same role and label can be swapped.
std::vector<Permutation> edge_generators(const Graph& pattern);

// A step of an instance C of a new pattern whose removal leaves an instance of the
// pattern it was made from: the place of the step, read through the stored embedding
// of that instance, the embedding itself, and the vertices of the step outside it.
struct OtherStep {
	Place place;
	std::vector<int> vertices;
	std::vector<int> ends;
};

// Generators of the automorphisms of the pattern made by adding an edge or a label at
// place to a pattern with n vertices, whose generators are given. reached is the orbit
// of place, embedding lays the new pattern over one of its instances, and others are
// steps of that instance. Those at places outside the orbit are ignored.
std::vector<Permutation> lookup_generators(const Place& place, const Orbit& reached,
                                           const std::vector<Permutation>& generators,
                                           int n, const std::vector<int>& embedding,
                                           const std::vector<OtherStep>& others);

} // namespace itgm::mining

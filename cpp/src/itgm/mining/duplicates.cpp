#include "itgm/mining/duplicates.hpp"

#include <algorithm>
#include <map>
#include <tuple>
#include <unordered_map>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm::mining {

const char* duplicates_name(Duplicates duplicates) {
	switch (duplicates) {
	case Duplicates::auto_:
		return "auto";
	case Duplicates::canonical:
		return "canonical";
	case Duplicates::isomorphism:
		return "isomorphism";
	case Duplicates::smallest:
		return "smallest";
	case Duplicates::lookup:
		return "lookup";
	case Duplicates::backward:
		return "backward";
	}
	return "";
}

Duplicates duplicates_from_name(const std::string& name) {
	std::string names;
	for (Duplicates d : duplicate_checks) {
		if (name == duplicates_name(d)) {
			return d;
		}
		names += (names.empty() ? "" : ", ") + detail::py_repr(duplicates_name(d));
	}
	throw MiningError("unknown duplicates " + detail::py_repr(name) +
	                  "; expected one of " + names);
}

int DuplicateCheck::add(const Extension& extension, const InstanceList& instances) {
	remember(extension, instances, count_);
	return count_++;
}

namespace {

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

// Graphs are also remembered exactly as they were built, so that one built again with
// the same numbering is recognized without another canonical form.
class CanonicalCheck : public DuplicateCheck {
public:
	std::optional<int> find(const Extension& extension) override {
		const Graph& graph = *extension.graph();
		auto known = built_.find(graph);
		if (known == built_.end()) {
			const int number =
			    forms_.try_emplace(codes::canonical_graph(graph), count_).first->second;
			known = built_.emplace(graph, number).first;
		}
		return known->second == count_ ? std::nullopt : std::optional(known->second);
	}

private:
	std::unordered_map<Graph, int> built_;
	std::unordered_map<Graph, int> forms_;
};

// What isomorphic graphs have in common: how many edges there are of each kind, size
// and label, and how many vertices with each label and numbers of edges.
struct Counts {
	// The part, the labels and the roles of the ends.
	using Kind = std::tuple<Part, IntSet, std::vector<int>>;
	using Vertex = std::pair<IntSet, std::map<std::pair<Kind, int>, int>>;
	std::map<Kind, int> edges;
	std::map<Vertex, int> vertices;

	explicit Counts(const Graph& g) {
		std::vector<Vertex> each;
		for (const IntSet& labels : g.vertex_labels()) {
			each.push_back({labels, {}});
		}
		for (const Edge& e : g.edges()) {
			const Ends ends = edge_ends(e);
			std::vector<int> roles;
			for (const auto& end : ends) {
				roles.push_back(end.second);
			}
			std::sort(roles.begin(), roles.end());
			const Kind kind(e.part(), e.labels(), roles);
			++edges[kind];
			for (const auto& [v, role] : ends) {
				++each[at(v)].second[{kind, role}];
			}
		}
		for (Vertex& v : each) {
			++vertices[std::move(v)];
		}
	}
	friend bool operator<(const Counts& a, const Counts& b) {
		return std::tie(a.edges, a.vertices) < std::tie(b.edges, b.vertices);
	}
};

// Whether two graphs with the same counts are isomorphic, by searching for a way to lay
// h over g. With equal numbers of vertices, edges and labels, any instance of h in g is
// an isomorphism, so the search may stop at the first one, which is what a limit of 0
// instances does.
bool same_pattern(const Graph& g, const Graph& h) {
	if (g.minimal_type() != h.minimal_type()) {
		return false; // one has parallel edges and the other does not
	}
	try {
		compression::find_instances(g, h, 0);
	} catch (const CompressionError&) {
		return true;
	}
	return false;
}

class IsomorphismCheck : public DuplicateCheck {
public:
	std::optional<int> find(const Extension& extension) override {
		auto& alike = known_[Counts(*extension.graph())];
		for (const auto& [other, number] : alike) {
			if (same_pattern(*extension.graph(), *other)) {
				return number;
			}
		}
		alike.emplace_back(extension.graph(), count_);
		return std::nullopt;
	}

private:
	std::map<Counts, std::vector<std::pair<std::shared_ptr<const Graph>, int>>> known_;
};

// Keeps one instance of each known pattern, but has to collect the instances of every
// duplicate.
class SmallestCheck : public DuplicateCheck {
public:
	std::optional<int> find(const Extension& /*extension*/) override {
		return std::nullopt;
	}
	int add(const Extension& extension, const InstanceList& instances) override {
		// Instance lists are sorted by key.
		Key key = extension.parent().extender().key(
		    *extension.graph(), instances.vertices(0), instances.edges(0));
		const auto [it, fresh] = smallest_.try_emplace(std::move(key), count_);
		count_ += fresh ? 1 : 0;
		return it->second;
	}

private:
	std::unordered_map<Key, int, KeyHash> smallest_;
};

// Keeps every instance of every known pattern.
class LookupCheck : public DuplicateCheck {
public:
	std::optional<int> find(const Extension& extension) override {
		const auto it = instances_.find(extension.one_key());
		return it == instances_.end() ? std::nullopt : std::optional(it->second);
	}

protected:
	void remember(const Extension& extension, const InstanceList& instances,
	              int number) override {
		const KeyMaker keyed(extension.parent().extender(), *extension.graph());
		Key key;
		for (std::size_t i = 0; i < instances.size(); ++i) {
			keyed(instances.vertices(i), instances.edges(i), key);
			instances_.emplace(key, number);
		}
	}

private:
	std::unordered_map<Key, int, KeyHash> instances_;
};

// Finds the places of the pattern being extended that lead to known patterns.
//
// A place leads to a known pattern exactly when some step back from any one instance of
// that pattern leaves an instance of the pattern being extended, and the step is at
// that place or an equivalent one. So a duplicate is recognized before it is built. The
// check keeps, for one instance of each known pattern, what is left after each step
// back.
class BackwardCheck : public DuplicateCheck {
public:
	void start(const Parent& parent) override {
		marked_.clear();
		const auto mark = [&](const std::vector<std::pair<Step, int>>& steps,
		                      std::size_t i) {
			for (const auto& [step, number] : steps) {
				marked_.insert_or_assign(parent.place_of(step, i), number);
			}
		};
		if (rests_.size() < parent.instances().size()) {
			for (const auto& [rest, steps] : rests_) {
				if (const auto i = parent.lookup(rest)) {
					mark(steps, *i);
				}
			}
		} else {
			parent.for_each_key([&](const Key& key, std::size_t i) {
				const auto it = rests_.find(key);
				if (it != rests_.end()) {
					mark(it->second, i);
				}
			});
		}
	}

	std::optional<int> find(const Extension& extension) override {
		if (marked_.empty()) {
			return std::nullopt;
		}
		for (const Place& place : extension.reached().places()) {
			const auto it = marked_.find(place);
			if (it != marked_.end()) {
				return it->second;
			}
		}
		return std::nullopt;
	}

	void remember(const Extension& extension, const InstanceList& instances,
	              int number) override {
		const Parent& parent = extension.parent();
		for (auto& [rest, step] : parent.extender().undo(
		         *extension.graph(), instances.vertices(0), instances.edges(0))) {
			if (const auto i = parent.lookup(rest)) {
				// Another place of this parent can lead here too.
				marked_.insert_or_assign(parent.place_of(step, *i), number);
			}
			rests_[rest].emplace_back(step, number);
		}
	}

private:
	std::unordered_map<Key, std::vector<std::pair<Step, int>>, KeyHash> rests_;
	std::unordered_map<Place, int, PlaceHash> marked_;
};

// Picks a check for each extension.
//
// Collecting a few instances is the fastest way to recognize a pattern, so an extension
// with fewer than many steps goes to the smallest-instance check. One with more is
// first given to the backward check, which only gets ready for a parent, and only
// remembers a pattern, when such an extension needs it. What it does not know may still
// be a pattern that was found with few steps, so the smallest-instance check, which
// remembers every pattern, always has the last word.
class AutoCheck : public SmallestCheck {
public:
	explicit AutoCheck(std::size_t many) : many_(many) {}

	void start(const Parent& /*parent*/) override {
		ready_ = false;
	}
	std::optional<int> find(const Extension& extension) override {
		if (extension.num_found() < many_) {
			return std::nullopt;
		}
		if (!ready_) {
			backward_.start(extension.parent());
			ready_ = true;
		}
		return backward_.find(extension);
	}
	int add(const Extension& extension, const InstanceList& instances) override {
		const int number = SmallestCheck::add(extension, instances);
		if (extension.num_found() >= many_) {
			backward_.remember(extension, instances, number);
		}
		return number;
	}

private:
	std::size_t many_;
	BackwardCheck backward_;
	bool ready_ = false;
};

} // namespace

std::unique_ptr<DuplicateCheck> make_check(Duplicates duplicates, std::size_t many) {
	switch (duplicates) {
	case Duplicates::auto_:
		break;
	case Duplicates::canonical:
		return std::make_unique<CanonicalCheck>();
	case Duplicates::isomorphism:
		return std::make_unique<IsomorphismCheck>();
	case Duplicates::smallest:
		return std::make_unique<SmallestCheck>();
	case Duplicates::lookup:
		return std::make_unique<LookupCheck>();
	case Duplicates::backward:
		return std::make_unique<BackwardCheck>();
	}
	return std::make_unique<AutoCheck>(many);
}

} // namespace itgm::mining
